"""Does a history export that leaves out older deals make a steady business look slow?

Eight simulated businesses with no slowdown, each exported two ways:
  every change since the start, and only deals created since January 2025.

  python scripts/history_cut_check.py
"""
from datetime import date
from pathlib import Path
import sys

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_outlook_demo import history  # noqa: E402
from revenue_engine.outlook import DEMO_STAGES, outlook  # noqa: E402
from revenue_engine.simulate import clean_for_model, generate  # noqa: E402

AS_OF, STAGES = date(2026, 10, 30), DEMO_STAGES.split(",")
NUMBER = {s: i for i, s in enumerate((*STAGES, "Closed Won", "Closed Lost"))}


def run(seed):
    cfg = yaml.safe_load(Path("config/scale20k.yaml").read_text(encoding="utf-8"))
    cfg["seed"] = seed
    cfg["simulation"].update(n_opportunities=5000, regime_shift_enabled=False)
    raw = clean_for_model(generate(cfg))
    rows = history(raw)
    created = rows.opportunity_id.map(raw["opportunities"].set_index("opportunity_id").created_at)
    out = {}
    for name, part in (("every change", rows), ("deals created since January 2025", rows[created >= "2025-01-03"])):
        data = outlook([(i, at.date(), NUMBER[s], a) for i, at, s, a in part.itertuples(index=False) if at.date() <= AS_OF], STAGES, AS_OF)
        weeks = data["weekly_speed"]
        flags = [w["caution"] for w in weeks]
        out[name] = (sum(w["moved"] for w in weeks) / sum(w["expected"] for w in weeks),
                     sum(b and not a for a, b in zip([False, *flags], flags)))
    return out


if __name__ == "__main__":
    results = [run(seed) for seed in range(5201, 5209)]
    for name in results[0]:
        speed, opened = np.mean([r[name] for r in results], 0)
        print(f"{name}: average speed {speed:.1%}, false cautions opened per half-year {opened:.2f}")
