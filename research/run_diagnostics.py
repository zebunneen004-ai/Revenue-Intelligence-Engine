from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from revenue_engine.diagnostics import run

summary = run(Path(__file__).resolve().parents[1], 60)
print("Diagnostics complete. All numerical results are on synthetic data.")
print("Brier delta 95% CI:", summary["probability_bootstrap"][0]["p2_5"], summary["probability_bootstrap"][0]["p97_5"])
