from __future__ import annotations
from pathlib import Path
import pandas as pd


def load_clean(root: str | Path) -> dict[str, pd.DataFrame]:
    root = Path(root)
    out = {}
    for p in (root / "data" / "clean").glob("*.csv"):
        out[p.stem] = pd.read_csv(p, parse_dates=[c for c in ["created_at","closed_at","initial_close_date","entered_at","activity_at","effective_at","close_date"] if c in pd.read_csv(p, nrows=0).columns])
    return out


def validate(tables: dict[str, pd.DataFrame]) -> list[str]:
    errors: list[str] = []
    opp = tables["opportunities"]
    stage = tables["stage_history"]
    act = tables["activities"]
    amt = tables["amount_history"]
    close = tables["close_date_history"]
    fc = tables["forecast_history"]

    if not opp["opportunity_id"].is_unique:
        errors.append("opportunity_id is not unique")
    if not tables["accounts"]["account_id"].is_unique:
        errors.append("account_id is not unique")
    if not tables["reps"]["rep_id"].is_unique:
        errors.append("rep_id is not unique")
    if not opp["account_id"].isin(tables["accounts"]["account_id"]).all():
        errors.append("opportunities reference nonexistent accounts")
    if not opp["rep_id"].isin(tables["reps"]["rep_id"]).all():
        errors.append("opportunities reference nonexistent reps")
    if len(act) and not act["activity_id"].is_unique:
        errors.append("activity_id is not unique")
    if len(amt) and (pd.to_numeric(amt["amount"], errors="coerce").isna() | (pd.to_numeric(amt["amount"], errors="coerce") <= 0)).any():
        errors.append("invalid or nonpositive opportunity amount")

    valid_opp = set(opp["opportunity_id"])
    for name, df in [("stage_history", stage), ("activities", act), ("amount_history", amt), ("close_date_history", close), ("forecast_history", fc)]:
        bad = set(df["opportunity_id"]) - valid_opp
        if bad:
            errors.append(f"{name} has unknown opportunity ids")

    created = pd.to_datetime(opp.set_index("opportunity_id")["created_at"])
    for df, timestamp, label in [
        (act, "activity_at", "activities"),
        (stage, "entered_at", "stage history"),
        (amt, "effective_at", "amount history"),
        (close, "effective_at", "close-date history"),
        (fc, "effective_at", "forecast history"),
    ]:
        if len(df):
            created_at = pd.to_datetime(df["opportunity_id"].map(created))
            event_at = pd.to_datetime(df[timestamp])
            if (event_at < created_at).any():
                errors.append(f"{label} before opportunity creation")

    # Simulator-only hidden columns must not leak into model-facing tables.
    for name, df in tables.items():
        leaked = [c for c in df.columns if c.startswith("hidden_") or c.startswith("true_")]
        if leaked:
            errors.append(f"hidden ground-truth leakage in {name}: {leaked}")

    # Terminal-stage consistency.
    terminal = stage[stage["stage"].isin(["Closed Won", "Closed Lost"])].sort_values(["opportunity_id", "entered_at"]).groupby("opportunity_id").tail(1)
    term_map = terminal.set_index("opportunity_id")["stage"].to_dict()
    for r in opp.itertuples(index=False):
        if r.final_status in ["Closed Won", "Closed Lost"] and term_map.get(r.opportunity_id) != r.final_status:
            errors.append(f"terminal mismatch for {r.opportunity_id}")
            break

    return errors
