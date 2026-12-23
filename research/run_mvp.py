from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from revenue_engine.simulate import run as run_stage1
from revenue_engine.qa import load_clean, validate
from revenue_engine.mvp import run as run_mvp
from revenue_engine.diagnostics import run as run_diagnostics

import argparse
parser = argparse.ArgumentParser()
parser.add_argument("--config", default="config/mvp.yaml")
args = parser.parse_args()
CONFIG = str((Path(__file__).resolve().parents[1] / args.config).resolve())
run_stage1(CONFIG)
errors = validate(load_clean(Path(__file__).resolve().parents[1]))
if errors:
    raise SystemExit("QA failed:\n- " + "\n- ".join(errors))
summary = run_mvp(CONFIG)
diagnostics = run_diagnostics(Path(__file__).resolve().parents[1], int(summary["horizon_days"]))
print("MVP and diagnostics complete. All numerical results are on synthetic data.")
print(f"Best 60-day revenue model: {summary['best_test_revenue_model']}")
print(f"Best test revenue MAE: AED {summary['best_test_revenue_mae']:,.0f}")
