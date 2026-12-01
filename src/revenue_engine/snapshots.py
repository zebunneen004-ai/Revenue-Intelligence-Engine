from __future__ import annotations
import numpy as np
import pandas as pd

STAGE_ORDER = {"Prospect": 0, "Develop": 1, "Propose": 2, "Contract": 3}


def _snapshot_dates(start: str, end: str) -> pd.DatetimeIndex:
    return pd.date_range(pd.Timestamp(start), pd.Timestamp(end), freq="W-FRI")


def _asof_by_opp(left: pd.DataFrame, right: pd.DataFrame, left_on: str, right_on: str, cols: list[str]) -> pd.DataFrame:
    # merge_asof requires global sorting by the time key.
    l = left.sort_values([left_on, "opportunity_id"]).copy()
    r = right[["opportunity_id", right_on] + cols].sort_values([right_on, "opportunity_id"]).copy()
    out = pd.merge_asof(
        l,
        r,
        left_on=left_on,
        right_on=right_on,
        by="opportunity_id",
        direction="backward",
        allow_exact_matches=True,
    )
    return out.sort_values("_row_id").drop(columns=[right_on])


def build_snapshots(tables: dict[str, pd.DataFrame], cfg: dict, horizon_days: int = 60) -> pd.DataFrame:
    ev = cfg["evaluation"]
    periods = [
        ("train", ev["train_start"], ev["train_end"]),
        ("validation", ev["validation_start"], ev["validation_end"]),
        ("calibration", ev["calibration_start"], ev["calibration_end"]),
        ("test", ev["test_start"], ev["test_end"]),
    ]
    drows = []
    for era, a, b in periods:
        for d in _snapshot_dates(a, b):
            drows.append((era, d))
    dates = pd.DataFrame(drows, columns=["era", "snapshot_date"])

    opp = tables["opportunities"].copy()
    stage = tables["stage_history"].copy()
    act = tables["activities"].copy()
    amount = tables["amount_history"].copy()
    close = tables["close_date_history"].copy()
    fc = tables["forecast_history"].copy()
    acc = tables["accounts"].copy()
    reps = tables["reps"].copy()

    for c in ["created_at", "closed_at", "initial_close_date"]:
        opp[c] = pd.to_datetime(opp[c], errors="coerce")
    stage["entered_at"] = pd.to_datetime(stage["entered_at"])
    act["activity_at"] = pd.to_datetime(act["activity_at"])
    amount["effective_at"] = pd.to_datetime(amount["effective_at"])
    close["effective_at"] = pd.to_datetime(close["effective_at"])
    close["close_date"] = pd.to_datetime(close["close_date"], errors="coerce")
    fc["effective_at"] = pd.to_datetime(fc["effective_at"])

    # Expand only dates on which each opportunity is actually open. This avoids
    # a large (opportunities x all calendar dates) Cartesian product at 10k+ scale.
    calendar = dates["snapshot_date"].to_numpy(dtype="datetime64[ns]")
    created = opp["created_at"].to_numpy(dtype="datetime64[ns]")
    closed = opp["closed_at"].to_numpy(dtype="datetime64[ns]")
    first = np.searchsorted(calendar, created, side="left")
    last = np.where(pd.isna(closed), len(calendar), np.searchsorted(calendar, closed, side="left"))
    counts = np.maximum(last - first, 0)
    keep_opp = np.repeat(np.arange(len(opp)), counts)
    offsets = np.repeat(np.cumsum(counts) - counts, counts)
    keep_dates = np.repeat(first, counts) + np.arange(len(keep_opp)) - offsets
    base = opp.iloc[keep_opp][["opportunity_id","account_id","rep_id","product","created_at","closed_at","final_status"]].reset_index(drop=True)
    date_slice = dates.iloc[keep_dates].reset_index(drop=True)
    base = pd.concat([base, date_slice], axis=1)
    base["_row_id"] = np.arange(len(base))

    # Retain the *observed event timestamps* in the output for leakage auditing.
    nonterminal = stage[~stage.stage.isin(["Closed Won","Closed Lost"])].copy()
    nonterminal = nonterminal.sort_values(["opportunity_id", "entered_at", "event_index"])
    # Simulator events may revisit the SAME stage without a transition. Keep only
    # actual stage entries. Otherwise stage_age resets and stage_changes is inflated.
    previous_stage = nonterminal.groupby("opportunity_id")["stage"].shift()
    nonterminal = nonterminal.loc[previous_stage.isna() | nonterminal["stage"].ne(previous_stage)].copy()
    nonterminal["stage_entered_at"] = nonterminal["entered_at"]
    base = _asof_by_opp(base, nonterminal, "snapshot_date", "entered_at", ["stage", "stage_entered_at"])

    a = amount.rename(columns={"amount":"_amount"}).copy()
    a["amount_observed_at"] = a["effective_at"]
    base = _asof_by_opp(base, a, "snapshot_date", "effective_at", ["_amount", "amount_observed_at"]).rename(columns={"_amount":"amount"})
    c = close.rename(columns={"close_date":"_close_date"}).copy()
    c["close_date_observed_at"] = c["effective_at"]
    base = _asof_by_opp(base, c, "snapshot_date", "effective_at", ["_close_date", "close_date_observed_at"]).rename(columns={"_close_date":"close_date"})
    f = fc.rename(columns={"forecast_category":"_fc"}).copy()
    f["forecast_observed_at"] = f["effective_at"]
    base = _asof_by_opp(base, f, "snapshot_date", "effective_at", ["_fc", "forecast_observed_at"]).rename(columns={"_fc":"forecast_category"})

    base = base.merge(acc[["account_id","region","segment","industry"]], on="account_id", how="left")
    base = base.merge(reps[["rep_id","team","monthly_capacity_units"]].rename(columns={"team":"rep_team","monthly_capacity_units":"rep_capacity"}), on="rep_id", how="left")

    base["opportunity_age_days"] = (base.snapshot_date - base.created_at).dt.days.astype(int)
    base["stage_age_days"] = (base.snapshot_date - base.stage_entered_at).dt.days.astype(int)
    base["log_amount"] = np.log1p(base.amount.astype(float))

    # Per-opportunity vectorized history features.
    feature_cols = {
        "days_since_last_activity": np.full(len(base), 999, dtype=int),
        "meetings_30d": np.zeros(len(base), dtype=int),
        "emails_30d": np.zeros(len(base), dtype=int),
        "calls_30d": np.zeros(len(base), dtype=int),
        "stage_changes": np.zeros(len(base), dtype=int),
        "stage_regressions": np.zeros(len(base), dtype=int),
        "close_date_revisions": np.zeros(len(base), dtype=int),
        "amount_revisions": np.zeros(len(base), dtype=int),
    }

    base_idx_by_opp = base.groupby("opportunity_id").indices
    act_groups = {k:g.sort_values("activity_at") for k,g in act.groupby("opportunity_id")}
    st_groups = {k:g.sort_values("entered_at") for k,g in nonterminal.groupby("opportunity_id")}
    close_groups = {k:g.sort_values("effective_at") for k,g in close.groupby("opportunity_id")}
    amount_groups = {k:g.sort_values("effective_at") for k,g in amount.groupby("opportunity_id")}

    for oid, idx in base_idx_by_opp.items():
        pos = np.asarray(idx, dtype=int)
        sdates = base.iloc[pos].snapshot_date.to_numpy(dtype="datetime64[ns]")

        ag = act_groups.get(oid)
        if ag is not None and len(ag):
            all_t = ag.activity_at.to_numpy(dtype="datetime64[ns]")
            right = np.searchsorted(all_t, sdates, side="right")
            last_idx = right - 1
            valid = last_idx >= 0
            last_t = np.full(len(pos), np.datetime64("NaT"), dtype="datetime64[ns]")
            last_t[valid] = all_t[last_idx[valid]]
            days = np.full(len(pos), 999, dtype=int)
            days[valid] = ((sdates[valid] - last_t[valid]) / np.timedelta64(1,"D")).astype(int)
            feature_cols["days_since_last_activity"][pos] = days
            lower_dates = sdates - np.timedelta64(30,"D")
            for typ, col in [("Meeting","meetings_30d"),("Email","emails_30d"),("Call","calls_30d")]:
                tt = ag.loc[ag.activity_type.eq(typ), "activity_at"].to_numpy(dtype="datetime64[ns]")
                if len(tt):
                    hi = np.searchsorted(tt, sdates, side="right")
                    lo = np.searchsorted(tt, lower_dates, side="right")
                    feature_cols[col][pos] = hi-lo

        sg = st_groups.get(oid)
        if sg is not None and len(sg):
            times = sg.entered_at.to_numpy(dtype="datetime64[ns]")
            seq = np.array([STAGE_ORDER[x] for x in sg.stage], dtype=int)
            changes_cum = np.arange(len(seq), dtype=int)
            reg_flags = np.zeros(len(seq), dtype=int)
            if len(seq)>1:
                reg_flags[1:] = (seq[1:] < seq[:-1]).astype(int)
            reg_cum = np.cumsum(reg_flags)
            k = np.searchsorted(times, sdates, side="right") - 1
            valid = k>=0
            feature_cols["stage_changes"][pos[valid]] = changes_cum[k[valid]]
            feature_cols["stage_regressions"][pos[valid]] = reg_cum[k[valid]]

        cg=close_groups.get(oid)
        if cg is not None and len(cg):
            tt=cg.effective_at.to_numpy(dtype="datetime64[ns]")
            k=np.searchsorted(tt,sdates,side="right")
            feature_cols["close_date_revisions"][pos]=np.maximum(k-1,0)
        mg=amount_groups.get(oid)
        if mg is not None and len(mg):
            tt=mg.effective_at.to_numpy(dtype="datetime64[ns]")
            k=np.searchsorted(tt,sdates,side="right")
            feature_cols["amount_revisions"][pos]=np.maximum(k-1,0)

    for c, arr in feature_cols.items():
        base[c]=arr
    base["activities_30d"] = base[["meetings_30d","emails_30d","calls_30d"]].sum(axis=1)

    # Final amount at closure (evaluation only, not a feature).
    amount_sorted = amount.sort_values(["opportunity_id","effective_at"])
    final_amount = {}
    for oid, g in amount_sorted.groupby("opportunity_id"):
        final_amount[oid]=float(g.iloc[-1].amount)

    hend = base.snapshot_date + pd.to_timedelta(horizon_days, unit="D")
    won = base.final_status.eq("Closed Won") & base.closed_at.notna() & (base.closed_at > base.snapshot_date) & (base.closed_at <= hend)
    lost = base.final_status.eq("Closed Lost") & base.closed_at.notna() & (base.closed_at > base.snapshot_date) & (base.closed_at <= hend)
    base[f"won_within_{horizon_days}"]=won.astype(int)
    base[f"lost_within_{horizon_days}"]=lost.astype(int)
    base[f"realized_revenue_{horizon_days}"]=[final_amount[o] if w else 0.0 for o,w in zip(base.opportunity_id,won)]
    base[f"close_date_in_window_{horizon_days}"]=base.close_date.notna() & (base.close_date > base.snapshot_date) & (base.close_date <= hend)

    return base.drop(columns=["_row_id"])


def leakage_errors(snapshots: pd.DataFrame, horizon_days: int=60) -> list[str]:
    errors=[]
    if (pd.to_datetime(snapshots.created_at)>pd.to_datetime(snapshots.snapshot_date)).any(): errors.append("future-created opportunity in snapshot")
    if (pd.to_datetime(snapshots.stage_entered_at)>pd.to_datetime(snapshots.snapshot_date)).any(): errors.append("future stage in snapshot")
    for col in ["amount_observed_at", "close_date_observed_at", "forecast_observed_at"]:
        if col in snapshots and (pd.to_datetime(snapshots[col]) > pd.to_datetime(snapshots.snapshot_date)).any():
            errors.append(f"future {col} in snapshot")
    closed=pd.to_datetime(snapshots.closed_at,errors="coerce")
    if (closed.notna() & (closed<=pd.to_datetime(snapshots.snapshot_date))).any(): errors.append("closed opportunity included as open")
    if snapshots[f"won_within_{horizon_days}"].isna().any(): errors.append("missing matured horizon labels")
    return errors
