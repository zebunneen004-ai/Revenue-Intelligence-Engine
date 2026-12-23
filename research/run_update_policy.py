from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from revenue_engine.update_policy import run

summary = run(Path(__file__).resolve().parents[1], 60, 13)
print("Update-policy comparison complete. All numerical results are on synthetic data.")
for row in summary["comparison"]:
    if row["model"] in {"baseline_3_hist_stage_revenue", "baseline_5_stage_age_logit_revenue", "candidate_logit_calibrated_revenue"}:
        print(row)
