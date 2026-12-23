from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import math
import numpy as np
import pandas as pd
import yaml

from .utils import write_csv, write_json, ensure_dir

STAGES = ["Prospect", "Develop", "Propose", "Contract"]
TERMINAL = ["Closed Won", "Closed Lost"]


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


@dataclass
class SimResult:
    accounts: pd.DataFrame
    reps: pd.DataFrame
    opportunities: pd.DataFrame
    stage_history: pd.DataFrame
    activities: pd.DataFrame
    amount_history: pd.DataFrame
    close_date_history: pd.DataFrame
    forecast_history: pd.DataFrame
    ground_truth: pd.DataFrame
    oracle_state_history: pd.DataFrame


def _sample_created_dates(rng: np.random.Generator, start: pd.Timestamp, end: pd.Timestamp, n: int) -> pd.DatetimeIndex:
    days = pd.date_range(start, end, freq="D")
    month = days.month.to_numpy()
    # Mild seasonality: stronger Jan-Mar/Sep-Nov, softer Jul-Aug/Dec.
    weights = np.ones(len(days), dtype=float)
    weights[np.isin(month, [1, 2, 3, 9, 10, 11])] *= 1.18
    weights[np.isin(month, [7, 8, 12])] *= 0.78
    weights /= weights.sum()
    idx = rng.choice(len(days), size=n, p=weights)
    return pd.DatetimeIndex(days[idx]).sort_values()


def _seasonal_days(rng: np.random.Generator, now: pd.Timestamp, days: int, season: dict[str, float]) -> int:
    """Optional calendar effects on a stage wait. They move timing and never change who wins.

    Summer lengthens waits that start in July or August. Quarter-end pull-forward moves
    some events due in the two weeks after a quarter closes into its final ten days.
    """
    if now.month in (7, 8):
        days = round(days * season["summer_wait_multiplier"])
    quarter_end = now + pd.offsets.QuarterEnd(0)
    late = days - (quarter_end - now).days
    if 0 < late <= 14 and rng.random() < season["quarter_end_pull_probability"]:
        target = (quarter_end - now).days - int(rng.integers(0, 10))
        if target >= 2:
            days = target
    return int(days)


def generate(cfg: dict[str, Any]) -> SimResult:
    seed = int(cfg["seed"])
    scfg = cfg["simulation"]
    rng = np.random.default_rng(seed)
    # A separate stream leaves every archived simulation unchanged when this is off.
    season = scfg.get("seasonality")
    season_rng = np.random.default_rng([seed, 1])
    start = pd.Timestamp(scfg["start_date"])
    end = pd.Timestamp(scfg["end_date"])
    shift_enabled = bool(scfg.get("regime_shift_enabled", True))
    shift = pd.Timestamp(scfg["regime_shift_date"]) if shift_enabled else pd.Timestamp("2099-01-01")

    regions = scfg["regions"]
    segments = scfg["segments"]
    industries = scfg["industries"]
    products = scfg["products"]

    # ---------- Accounts ----------
    n_accounts = int(scfg["n_accounts"])
    accounts = pd.DataFrame({
        "account_id": [f"ACC{i:05d}" for i in range(1, n_accounts + 1)],
        "region": rng.choice(regions, n_accounts, p=[0.42, 0.28, 0.09, 0.08, 0.05, 0.08]),
        "segment": rng.choice(segments, n_accounts, p=[0.44, 0.36, 0.20]),
        "industry": rng.choice(industries, n_accounts),
    })
    account_quality = rng.normal(0, 1, n_accounts)
    procurement_friction = rng.normal(0, 1, n_accounts)

    # ---------- Reps ----------
    n_reps = int(scfg["n_reps"])
    reps = pd.DataFrame({
        "rep_id": [f"REP{i:03d}" for i in range(1, n_reps + 1)],
        "region": rng.choice(regions, n_reps, p=[0.35, 0.30, 0.10, 0.08, 0.05, 0.12]),
        "team": rng.choice(["Enterprise", "Commercial", "Growth"], n_reps, p=[0.30, 0.45, 0.25]),
        "monthly_capacity_units": rng.integers(75, 126, n_reps),
    })
    rep_skill = rng.normal(0, 0.55, n_reps)
    rep_optimism = rng.normal(0.15, 0.45, n_reps)
    rep_logging = np.clip(rng.beta(6, 2, n_reps), 0.35, 0.98)

    account_index = accounts.set_index("account_id")
    rep_index = reps.set_index("rep_id")

    # ---------- Opportunity creation ----------
    # Optional shape of the business. Left out, every draw and every result is exactly as before.
    shape = {"stage_days": 1.0, "amount_sigma": 0.75, "hidden_quality": 1.0, "win_shift": 0.0, "large_deal_days": 0.0, "post_loss_shift": 0.0,
             **scfg.get("shape", {})}
    if len(shape) > 6:
        raise ValueError("Unknown shape setting: " + ", ".join(sorted(shape)))
    n_opps = int(scfg["n_opportunities"])
    created_dates = _sample_created_dates(rng, start, end - pd.Timedelta(days=30), n_opps)
    opp_rows, stage_rows, act_rows, amount_rows, close_rows, fc_rows, gt_rows, oracle_state_rows = [], [], [], [], [], [], [], []

    stage_base_days = {"Prospect": 18, "Develop": 28, "Propose": 24, "Contract": 16}
    stage_activity_rate = {"Prospect": 0.8, "Develop": 1.5, "Propose": 2.0, "Contract": 1.8}
    product_amt = {"Core Platform": 1.00, "Analytics": 0.75, "Risk": 1.25, "Workflow": 0.90}
    seg_amt = {"SMB": 0.45, "Mid-Market": 1.0, "Enterprise": 2.4}

    for j, created in enumerate(created_dates, start=1):
        opp_id = f"OPP{j:06d}"
        acc_pos = int(rng.integers(0, n_accounts))
        account_id = accounts.iloc[acc_pos]["account_id"]
        acc = account_index.loc[account_id]
        # Prefer reps in account region but allow cross-region assignment.
        region_matches = reps.index[reps["region"].eq(acc["region"])].to_numpy()
        rep_pos = int(rng.choice(region_matches)) if len(region_matches) and rng.random() < 0.78 else int(rng.integers(0, n_reps))
        rep_id = reps.iloc[rep_pos]["rep_id"]
        rep = rep_index.loc[rep_id]
        product = str(rng.choice(products))

        base_amount = rng.lognormal(mean=np.log(65000), sigma=shape["amount_sigma"])
        amount = float(np.clip(base_amount * seg_amt[acc["segment"]] * product_amt[product], 5000, 1_500_000))
        hidden_intent = float(rng.normal(0, 1)) * shape["hidden_quality"]
        hidden_budget = float(account_quality[acc_pos] + rng.normal(0, 0.75)) * shape["hidden_quality"]
        friction = float(procurement_friction[acc_pos])
        skill = float(rep_skill[rep_pos])
        optimism = float(rep_optimism[rep_pos])
        base_missing = float(scfg.get("activity_missing_base", 0.0))
        logging_propensity = float(np.clip(rep_logging[rep_pos] * (1.0 - base_missing), 0.20, 0.99))
        post_regime = created >= shift
        # Large deals can take longer: days grow with the deal's size against a typical one.
        pace_days = shape["stage_days"] * (1.0 if not shape["large_deal_days"] else (amount / 65000) ** shape["large_deal_days"])

        # Initial close date is rep-entered and noisy, not the true event date.
        expected_cycle = 88 * pace_days * ({"SMB": 0.75, "Mid-Market": 1.0, "Enterprise": 1.45}[acc["segment"]])
        expected_cycle *= scfg["regime_post_cycle_multiplier"] if post_regime else 1.0
        expected_cycle *= np.exp(0.18 * friction - 0.12 * hidden_intent - 0.08 * skill)
        initial_close = created + pd.Timedelta(days=int(np.clip(rng.normal(expected_cycle, 18), 20, 300)))

        opp_rows.append({
            "opportunity_id": opp_id,
            "account_id": account_id,
            "rep_id": rep_id,
            "product": product,
            "created_at": created,
            "initial_amount": round(amount, 2),
            "initial_close_date": initial_close,
        })
        amount_rows.append({"opportunity_id": opp_id, "effective_at": created, "amount": round(amount, 2), "reason": "created"})
        close_rows.append({"opportunity_id": opp_id, "effective_at": created, "close_date": initial_close, "reason": "created"})

        current_stage = "Prospect"
        current_time = created
        previous_stage = None
        stage_visits = {s: 0 for s in STAGES}
        regressions = 0
        progression_streak = 0
        closure = None
        closure_time = None
        current_close = initial_close
        current_amount = amount

        for event_idx in range(30):
            if current_time >= end:
                break
            stage_visits[current_stage] += 1
            entry_time = current_time
            stage_rows.append({
                "opportunity_id": opp_id,
                "stage": current_stage,
                "entered_at": entry_time,
                "event_index": event_idx,
            })
            # Oracle-only causal state at the BEGINNING of the waiting interval.
            # Crucially omit the future sampled wait, transition draw, and outcome.
            oracle_state_rows.append({
                "opportunity_id": opp_id,
                "entered_at": entry_time,
                "event_index": event_idx,
                "stage": current_stage,
                "stage_visits_prospect": stage_visits["Prospect"],
                "stage_visits_develop": stage_visits["Develop"],
                "stage_visits_propose": stage_visits["Propose"],
                "stage_visits_contract": stage_visits["Contract"],
                "regressions": regressions,
                "progression_streak": progression_streak,
                "current_amount": current_amount,
                "hidden_intent": hidden_intent,
                "hidden_budget_quality": hidden_budget,
                "hidden_procurement_friction": friction,
                "hidden_rep_skill": skill,
            })

            # Non-Markov waiting time: depends on current stage + prior path + latent factors + regime.
            base_days = stage_base_days[current_stage] * pace_days
            history_penalty = 1 + 0.17 * regressions + 0.08 * max(stage_visits[current_stage] - 1, 0)
            regime_cycle = scfg["regime_post_cycle_multiplier"] if current_time >= shift else 1.0
            duration_mult = np.exp(0.13 * friction - 0.10 * hidden_intent - 0.08 * skill)
            wait_days = int(np.clip(rng.lognormal(np.log(base_days * history_penalty * regime_cycle * duration_mult), 0.42), 2, 180))
            if season:
                wait_days = _seasonal_days(season_rng, current_time, wait_days, season)
            next_time = min(current_time + pd.Timedelta(days=wait_days), end)

            # Activities between stage events. True interactions are generated first, then imperfectly logged.
            span_days = max((next_time - current_time).days, 1)
            true_rate = stage_activity_rate[current_stage] * (span_days / 14) * np.exp(0.22 * hidden_intent + 0.10 * skill)
            n_true = int(rng.poisson(max(true_rate, 0.05)))
            for _ in range(n_true):
                act_day = current_time + pd.Timedelta(days=int(rng.integers(0, span_days + 1)))
                act_type = str(rng.choice(["Meeting", "Email", "Call"], p=[0.25, 0.50, 0.25]))
                # Logging missingness is rep-specific and slightly worse post regime (stress / process degradation).
                log_prob = logging_propensity * (0.90 if act_day >= shift else 1.0)
                logged = rng.random() < log_prob
                if logged:
                    act_rows.append({
                        "activity_id": f"ACT{len(act_rows)+1:08d}",
                        "opportunity_id": opp_id,
                        "activity_at": act_day,
                        "activity_type": act_type,
                        "source": "true_logged",
                    })
            # Noisy/administrative activities unrelated to progress.
            for _ in range(int(rng.poisson(0.12 * span_days / 14))):
                act_day = current_time + pd.Timedelta(days=int(rng.integers(0, span_days + 1)))
                act_rows.append({
                    "activity_id": f"ACT{len(act_rows)+1:08d}",
                    "opportunity_id": opp_id,
                    "activity_at": act_day,
                    "activity_type": str(rng.choice(["Email", "Call"])),
                    "source": "noise_logged",
                })

            # Rep forecast category at current stage: noisy private signal + optimism bias.
            stage_score = {"Prospect": -1.25, "Develop": -0.55, "Propose": 0.20, "Contract": 0.95}[current_stage]
            private_signal = 0.45 * hidden_intent + 0.25 * hidden_budget + rng.normal(0, 0.75)
            perceived = stage_score + private_signal + optimism
            if perceived > 1.15:
                cat = "Commit"
            elif perceived > 0.10:
                cat = "Best Case"
            else:
                cat = "Pipeline"
            fc_rows.append({"opportunity_id": opp_id, "effective_at": current_time, "forecast_category": cat})

            # Occasional amount revisions.
            if rng.random() < float(scfg["amount_revision_probability"]) * min(span_days / 45, 1.0):
                factor = float(np.clip(rng.lognormal(0.0, 0.13), 0.65, 1.45))
                current_amount = float(np.clip(current_amount * factor, 2500, 2_000_000))
                amount_rows.append({
                    "opportunity_id": opp_id,
                    "effective_at": next_time,
                    "amount": round(current_amount, 2),
                    "reason": "commercial_revision",
                })

            # Close-date pushing. Optimistic reps push less early and more after slippage becomes obvious.
            if rng.random() < float(scfg["close_date_revision_probability"]) * min(span_days / 50, 1.0):
                push = int(np.clip(rng.normal(22 + 8 * max(optimism, 0), 12), 5, 75))
                if next_time >= current_close - pd.Timedelta(days=12) or rng.random() < 0.35:
                    current_close = max(current_close, next_time) + pd.Timedelta(days=push)
                    close_rows.append({
                        "opportunity_id": opp_id,
                        "effective_at": next_time,
                        "close_date": current_close,
                        "reason": "rep_revision",
                    })

            if next_time >= end:
                current_time = next_time
                break

            # Transition logic deliberately non-Markov: hidden intent, rep skill, current regime,
            # stage visit count, regressions, prior direction and deal economics all matter.
            stage_idx = STAGES.index(current_stage)
            regime_penalty = math.log(float(scfg["regime_post_conversion_multiplier"])) if next_time >= shift else 0.0
            progress_logit = (
                -0.05
                + 0.62 * hidden_intent
                + 0.30 * hidden_budget
                + 0.22 * skill
                - 0.24 * friction
                + 0.16 * progression_streak
                - 0.38 * regressions
                - 0.17 * max(stage_visits[current_stage] - 1, 0)
                + regime_penalty + shape["win_shift"]
                - 0.06 * math.log1p(current_amount / 100000)
            )
            p_progress = sigmoid(progress_logit)
            p_loss = sigmoid(-1.85 - 0.48 * hidden_intent - 0.28 * hidden_budget + 0.30 * friction + 0.16 * regressions - regime_penalty + (shape["post_loss_shift"] if next_time >= shift else 0.0))
            p_regress = 0.02 if stage_idx == 0 else min(0.06 + 0.04 * regressions + 0.03 * max(stage_visits[current_stage]-1, 0), 0.26)
            # Normalize event probabilities while leaving room for same-stage persistence via another visit.
            draw = rng.random()

            if current_stage == "Contract":
                p_win = sigmoid(0.45 + 0.72 * hidden_intent + 0.40 * hidden_budget + 0.20 * skill - 0.30 * friction + regime_penalty - 0.18 * regressions + shape["win_shift"])
                p_lose_contract = min(0.55, 0.20 + 0.30 * (1 - p_win))
                if draw < p_win:
                    closure = "Closed Won"
                elif draw < p_win + p_lose_contract:
                    closure = "Closed Lost"
                elif draw < p_win + p_lose_contract + p_regress:
                    previous_stage = current_stage
                    current_stage = "Propose"
                    regressions += 1
                    progression_streak = 0
                else:
                    # Remain Contract but next transition depends on prior visit count.
                    previous_stage = current_stage
                    progression_streak = max(progression_streak - 1, 0)
            else:
                # Loss can occur at every stage.
                if draw < p_loss:
                    closure = "Closed Lost"
                elif draw < p_loss + (1 - p_loss) * p_progress:
                    # Mostly progress one stage, occasionally skip one stage.
                    skip = 1 if (stage_idx <= 1 and rng.random() < 0.08 + 0.04 * max(hidden_intent, 0)) else 0
                    new_idx = min(stage_idx + 1 + skip, len(STAGES) - 1)
                    previous_stage = current_stage
                    current_stage = STAGES[new_idx]
                    progression_streak += 1
                elif draw < p_loss + (1 - p_loss) * p_progress + p_regress:
                    if stage_idx > 0:
                        previous_stage = current_stage
                        current_stage = STAGES[stage_idx - 1]
                        regressions += 1
                        progression_streak = 0
                else:
                    previous_stage = current_stage
                    progression_streak = max(progression_streak - 1, 0)

            current_time = next_time
            if closure:
                closure_time = current_time
                stage_rows.append({
                    "opportunity_id": opp_id,
                    "stage": closure,
                    "entered_at": closure_time,
                    "event_index": event_idx + 1,
                })
                break

        opp_rows[-1].update({
            "final_status": closure if closure else "Open",
            "closed_at": closure_time,
        })
        gt_rows.append({
            "opportunity_id": opp_id,
            "hidden_intent": hidden_intent,
            "hidden_budget_quality": hidden_budget,
            "hidden_procurement_friction": friction,
            "hidden_rep_skill": skill,
            "hidden_rep_optimism": optimism,
            "hidden_logging_propensity": logging_propensity,
            "created_post_regime_shift": bool(post_regime),
            "regression_count": regressions,
            "true_terminal_status": closure if closure else "Open",
            "true_terminal_at": closure_time,
        })

    return SimResult(
        accounts=accounts,
        reps=reps,
        opportunities=pd.DataFrame(opp_rows),
        stage_history=pd.DataFrame(stage_rows),
        activities=pd.DataFrame(act_rows),
        amount_history=pd.DataFrame(amount_rows),
        close_date_history=pd.DataFrame(close_rows),
        forecast_history=pd.DataFrame(fc_rows),
        ground_truth=pd.DataFrame(gt_rows),
        oracle_state_history=pd.DataFrame(oracle_state_rows),
    )


def clean_for_model(result: SimResult) -> dict[str, pd.DataFrame]:
    # Explicitly exclude simulator-only ground truth from model-facing clean tables.
    opp = result.opportunities.copy()
    for col in ["created_at", "closed_at", "initial_close_date"]:
        if col in opp:
            opp[col] = pd.to_datetime(opp[col])
    return {
        "accounts": result.accounts.copy(),
        "reps": result.reps.copy(),
        "opportunities": opp,
        "stage_history": result.stage_history.copy(),
        "activities": result.activities.copy(),
        "amount_history": result.amount_history.copy(),
        "close_date_history": result.close_date_history.copy(),
        "forecast_history": result.forecast_history.copy(),
    }


def run(config_path: str | Path = "config/mvp.yaml") -> dict[str, Any]:
    config_path = Path(config_path)
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    root = config_path.resolve().parents[1]
    result = generate(cfg)
    bronze_dir = ensure_dir(root / cfg["output"]["bronze_dir"])
    clean_dir = ensure_dir(root / cfg["output"]["clean_dir"])

    manifest = {"seed": cfg["seed"], "config": str(config_path), "bronze": [], "clean": []}
    for name in ["accounts", "reps", "opportunities", "stage_history", "activities", "amount_history", "close_date_history", "forecast_history", "ground_truth", "oracle_state_history"]:
        df = getattr(result, name)
        manifest["bronze"].append(write_csv(df, bronze_dir / f"{name}.csv"))

    for name, df in clean_for_model(result).items():
        manifest["clean"].append(write_csv(df, clean_dir / f"{name}.csv"))

    write_json(manifest, root / "results" / "stage1_manifest.json")
    return manifest


if __name__ == "__main__":
    run()
