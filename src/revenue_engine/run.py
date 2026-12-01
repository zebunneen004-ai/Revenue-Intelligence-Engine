from __future__ import annotations
import argparse
from pathlib import Path
from .simulate import run as run_sim
from .qa import load_clean, validate


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config/mvp.yaml")
    args = parser.parse_args()
    manifest = run_sim(args.config)
    root = Path(args.config).resolve().parents[1]
    errors = validate(load_clean(root))
    if errors:
        raise SystemExit("QA failed:\n- " + "\n- ".join(errors))
    print(f"Stage 1 complete. seed={manifest['seed']}; QA=PASS")

if __name__ == "__main__":
    main()
