"""Recalculate the published scenario results without rerunning the simulator."""
import csv
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/range_stress"
score = runpy.run_path(str(ROOT / "scripts/replicate_ranges.py"))["score"]


class StressStudyTests(unittest.TestCase):
    def test_summary_and_post_shift_coverage(self):
        rows = score(RESULTS / "weekly.csv")
        with (RESULTS / "by_seed.csv").open(encoding="utf-8", newline="") as f:
            self.assertEqual(list(csv.DictReader(f)), [{k: str(v) for k, v in row.items()} for row in rows])
        self.assertEqual(len(rows), 800)
        for row in rows:
            self.assertEqual(row["inside"] + row["below"] + row["above"], row["dates"])
            self.assertEqual(row["dates"], {"before": 6, "crossing": 8, "post": 26,
                                            "first_9": 9, "later": 17}[row["phase"]])
        for scenario, expected in (("stable", [434, 51, 35]), ("shift", [332, 183, 5])):
            part = [r for r in rows if (r["scenario"], r["phase"], r["target"], r["policy"])
                    == (scenario, "post", 80, "expanding")]
            self.assertEqual(len(part), 20)
            self.assertEqual([sum(r[k] for r in part) for k in ("inside", "below", "above")], expected)

    def test_all_counts_against_independent_week_index_calculation(self):
        weeks = {}
        with (RESULTS / "weekly.csv").open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                weeks.setdefault((r["seed"], r["scenario"]), []).append(
                    int(r["actual_fils"])-int(r["stage_fils"]))
        self.assertEqual(len(weeks), 40)
        with (RESULTS / "by_seed.csv").open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                errors = weeks[r["seed"], r["scenario"]]
                window = {"before": (20, 26), "crossing": (26, 34), "post": (34, 60),
                          "first_9": (34, 43), "later": (43, 60)}[r["phase"]]
                low, high = 0, 0
                for i in range(*window):
                    n = 12 if r["policy"] == "frozen" else i - 8
                    radius = sorted(abs(e) for e in errors[:n])[((n+1)*int(r["target"])-1)//100]
                    low += errors[i] < -radius
                    high += errors[i] > radius
                self.assertEqual((low, high), (int(r["below"]), int(r["above"])))

    def test_reject_unpaired_missing_and_duplicated_rows(self):
        lines = (RESULTS / "weekly.csv").read_text().splitlines()
        with TemporaryDirectory() as tmp:
            f = Path(tmp) / "weekly.csv"
            for altered in (lines[:-60], lines[:-1], lines+[lines[1]]):
                f.write_text("\n".join(altered), encoding="utf-8")
                with self.assertRaises(ValueError):
                    score(f)
