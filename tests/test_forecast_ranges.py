"""Checks against the shipped archive and adversarial changes to timing and evidence."""
import contextlib
import csv
from dataclasses import replace
from datetime import date, timedelta
from fractions import Fraction
import io
import json
from math import ceil
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
import unittest

from revenue_engine.forecast_ranges import (
    AUDIT, BASE, CORRECTED, MODELS, correction, evaluate, interval, main,
    read_audit, replay, study,
)
from revenue_engine.forecast_ranges_html import render

ROOT = Path(__file__).resolve().parents[1]


class RangeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = (ROOT / AUDIT).read_bytes()
        cls.weeks = read_audit(cls.raw)
        cls.data = study(cls.raw)

    def test_common_dates_and_reference_benchmark(self):
        self.assertEqual(len(self.weeks), 60)
        self.assertEqual(len(self.data["panels"]), 28)
        for panel in self.data["panels"]:
            self.assertEqual([r["date"] for r in panel["rows"]],
                             [w.day.isoformat() for w in self.weeks[20:]])
        moving, frozen = self.data["panels"][:2]
        self.assertEqual(moving["summary"], dict(dates=40, below=2, inside=34, above=4,
                                               mae=162102160, width=507743320, score=598530488))
        self.assertEqual(frozen["summary"]["inside"], 37)
        self.assertEqual(frozen["summary"]["width"], 638320962)

    def test_independently_reconstruct_every_range_and_score(self):
        # Use direct date selection, fractions and a separate quantile calculation.
        truth = {w.day: w.actual for w in self.weeks}
        estimates = {}
        for w in self.weeks:
            residuals = [v.actual - v.points[BASE] for v in self.weeks
                         if (w.day - v.day).days >= 60]
            adjustment = median(residuals) if residuals else 0
            shift = int(abs(adjustment) + 0.5) * (-1 if adjustment < 0 else 1)
            estimates[w.day] = {**w.points, CORRECTED: max(0, w.points[BASE]+shift)}
        count = 0
        for panel in self.data["panels"]:
            model = panel["model"]
            target = Fraction(panel["level"], 100)
            scores = []
            for r in panel["rows"]:
                when = date.fromisoformat(r["date"])
                days = [d for d in truth if (when - d).days >= 60]
                if panel["policy"] == "frozen":
                    days = days[:12]
                errors = sorted(abs(truth[d] - estimates[d][model]) for d in days)
                radius = errors[ceil(target * (len(days)+1))-1]
                point = estimates[when][model]
                low, high = max(point-radius, 0), point+radius
                self.assertEqual((r["point"], r["low"], r["high"], r["actual"]),
                                 (point, low, high, truth[when]))
                self.assertEqual(r["last_input"], days[-1].isoformat())
                self.assertEqual(r["mature_through"], (days[-1]+timedelta(days=60)).isoformat())
                miss = abs(truth[when] - max(low, min(high, truth[when])))
                scores.append(high-low + 2*miss/(1-target))
                self.assertEqual(r["score"], scores[-1])
                count += 1
            self.assertEqual(panel["summary"]["score"], int(sum(scores)/len(scores)+Fraction(1, 2)))
        self.assertEqual(count, 1120)

    def test_immature_and_future_results_cannot_change_issued_ranges(self):
        cutoff = self.weeks[38].day
        changed = [replace(w, actual=w.actual+10**10)
                   if (cutoff - w.day).days < 60 else w for w in self.weeks]
        _, original = replay(self.weeks)
        _, counterfactual = replay(changed)
        keys = ("point", "low", "high", "rank", "radius", "n")
        for a, b in zip(original, counterfactual, strict=True):
            if a["date"] <= cutoff.isoformat():
                self.assertEqual([a[k] for k in keys], [b[k] for k in keys])
        self.assertTrue(any(a["high"] != b["high"] for a, b in zip(original, counterfactual)))

    def test_60_day_cutoff_inclusive_and_no_early_estimate(self):
        with self.assertRaisesRegex(ValueError, "matured"):
            replay(self.weeks[:20])
        weeks = self.weeks[:21]
        # Move the final origin to exactly 60 days after the twelfth origin.
        boundary = weeks[11].day + timedelta(days=60)
        evidence, rows = replay(weeks[:-1]+[replace(weeks[-1], day=boundary)])
        self.assertEqual(evidence[-1]["mature_count"], 12)
        self.assertEqual(rows[0]["n"], 12)
        with self.assertRaises(ValueError):
            replay(weeks[:-1]+[replace(weeks[-1], day=boundary-timedelta(days=1))])

    def test_rank_rounding_zero_floor_and_inclusive_hits(self):
        bounds = interval(3, list(range(-12, 0)), 80)
        self.assertEqual(bounds, {"rank": 11, "radius": 11, "low": 0, "high": 14})
        for edge in (0, 14):
            self.assertEqual(evaluate(bounds, edge, 80)["outcome"], "inside")
        self.assertEqual(evaluate(bounds, 15, 80)["score"], 24)
        self.assertEqual(evaluate({"low": 5, "high": 9}, 3, 90)["score"], 44)
        self.assertEqual(interval(0, [0]*12, 90)["high"], 0)
        self.assertEqual(correction([1, 2]), 2)
        self.assertEqual(correction([-1, -2]), -2)
        self.assertEqual(correction([]), 0)
        with self.assertRaises(ValueError):
            interval(0, [1]*11, 90)
        with self.assertRaises(ValueError):
            interval(0, [1]*12, 95)

    def test_nonoverlap_sensitivity_uses_all_offsets(self):
        for p in self.data["panels"]:
            groups = p["nonoverlap_slices"]
            self.assertEqual(len(groups), 9)
            for key in ("inside", "below", "above", "dates"):
                self.assertEqual(sum(g[key] for g in groups), p["summary"][key])
            for i, g in enumerate(groups):
                block = p["rows"][i::9]
                self.assertEqual(g["first"], block[0]["date"])
                self.assertEqual(g["inside"], sum(r["outcome"] == "inside" for r in block))

    def test_reject_corruption_missing_model_and_bad_chronology(self):
        lines = self.raw.decode().splitlines()
        for rows in (lines[:1], lines[:-1], lines+[lines[1]], lines[:7]+lines[13:],
                     [lines[0]+",extra", *lines[1:]]):
            with self.assertRaises(ValueError):
                read_audit("\n".join(rows).encode())
        for col, value in [(1, "NaN"), (2, "1"), (3, "-1"), (4, "90000"), (5, "-1"),
                           (6, "Unknown"), (7, "1"), (8, "broken"), (0, "2026-01-01")]:
            altered = list(csv.reader(lines))
            altered[1][col] = value
            data = io.StringIO()
            csv.writer(data).writerows(altered)
            with self.subTest(column=col), self.assertRaises(ValueError):
                read_audit(data.getvalue().encode())

    def test_model_and_row_order_do_not_matter(self):
        lines = self.raw.decode().splitlines()
        swapped = "\n".join([lines[0], *reversed(lines[1:])])
        self.assertEqual(read_audit(swapped.encode()), self.weeks)
        self.assertEqual(len(MODELS), 6)

    def test_demo_reproduces_and_is_offline(self):
        html = render(self.data)
        public = ROOT / "examples/v2/forecast-ranges.html"
        self.assertEqual(public.read_text(encoding="utf-8"), html)
        self.assertNotIn("https://", html)
        self.assertIn("default-src 'none'", html)
        self.assertNotIn("__DATA__", html)

    def test_cli_matches_study_and_never_replaces_a_report(self):
        with TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            out = Path(tmp)/"report"
            args = ["--audit", str(ROOT / AUDIT), "--output", str(out)]
            self.assertEqual(main(args), 0)
            saved = json.loads((out / "forecast-ranges.json").read_text(encoding="utf-8"))
            self.assertEqual(saved, self.data)
            with self.assertRaises(SystemExit):
                main(args)
