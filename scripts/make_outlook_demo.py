"""Rebuild the simulated example used by `revenue-outlook --demo`: a business whose deals slow to 35% of normal speed.

  python scripts/make_outlook_demo.py
"""
import csv
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recovery_study as study  # noqa: E402

SEED, SLOWS, LAST, CREATED_FROM = 71006, "2026-11-06", "2026-12-04", "2024-10-01"
HEADER = ("Opportunity ID", "Last Modified", "To Stage", "Amount")


def business(seed):
    import yaml
    from revenue_engine.simulate import clean_for_model, generate
    cfg = yaml.safe_load(Path("config/scale20k.yaml").read_text(encoding="utf-8"))
    cfg["seed"] = seed
    cfg["simulation"].update(n_opportunities=2000, regime_shift_enabled=False)
    return clean_for_model(generate(cfg))


def history(raw):
    """One row per stage or amount change, the way a CRM history report lists them."""
    import pandas as pd
    stages = raw["stage_history"].rename(columns={"entered_at": "at"}).assign(kind=0)
    amounts = raw["amount_history"].sort_values("effective_at", kind="stable").rename(columns={"effective_at": "at"}).assign(kind=1)
    rows = pd.concat([stages, amounts[["opportunity_id", "at", "amount", "kind"]]])
    rows = rows.sort_values(["opportunity_id", "at", "kind", "event_index"], kind="stable")
    rows["stage"] = rows.groupby("opportunity_id").stage.ffill()
    rows["amount"] = rows.groupby("opportunity_id").amount.ffill()
    rows["amount"] = rows.groupby("opportunity_id").amount.bfill()
    return rows[["opportunity_id", "at", "stage", "amount"]]


def write(rows, path, places=2):
    with Path(path).open("w", encoding="utf-8", newline="") as f:
        out = csv.writer(f, lineterminator="\n")
        out.writerow(HEADER)
        out.writerows((deal, at.date().isoformat(), stage, f"{amount:.{places}f}") for deal, at, stage, amount in rows.itertuples(index=False))


def main():
    import pandas as pd
    raw = business(SEED)
    speed = np.ones(240)
    speed[(pd.Timestamp(SLOWS) - pd.Timestamp("2023-06-02")).days // 7:][:30] = 0.35
    raw = study.slow_clock(raw, speed)
    rows, created = history(raw), raw["opportunities"].set_index("opportunity_id").created_at
    rows = rows[(rows["at"] <= LAST) & (rows.opportunity_id.map(created) >= CREATED_FROM)]
    write(rows, "src/revenue_engine/web/demo-stage-history.csv", 0)


if __name__ == "__main__":
    main()
