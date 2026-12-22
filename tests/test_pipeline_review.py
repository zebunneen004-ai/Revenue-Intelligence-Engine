"""Independent examples and invariants for the two-endpoint review."""
import contextlib
from fractions import Fraction
from datetime import date, timedelta
import io
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import unittest

from revenue_engine.pipeline_review import demo, demo_capture, main
from revenue_engine.review_html import render
from revenue_engine.weighted_bridge import (
    ALL, TICKS, attribute, build, due_without_step, rate, read_capture, rounded, summarize,
)


class PipelineReviewTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def captures(self):
        return [read_capture(demo_capture(self.root, flag)) for flag in (False, True)]

    def test_demo_control_totals(self):
        result = demo()
        portfolio = result["views"][0]
        self.assertEqual(len(result["views"]), 11)
        self.assertEqual(portfolio["high"], {"count": 4, "amount": 158000000})
        self.assertEqual(portfolio["open_delta"], 115000000)
        self.assertEqual(portfolio["weighted_delta"], -55200000)
        self.assertEqual({r["key"]: r["amount"] for r in portfolio["drivers"]}, {
            "size": 13750000, "rate": -60750000, "won": -35700000,
            "lost": -12000000, "first": 34500000, "reopen": 11000000,
            "missing": -6000000,
        })
        self.assertEqual(portfolio["rounding"], 0)
        for view in result["views"]:
            self.assertEqual(view["start"]["ticks"] + sum(d["ticks"] for d in view["drivers"]),
                             view["end"]["ticks"])

    def test_wins_are_separate_and_split_reconciles_across_scopes(self):
        views = demo()["views"]
        self.assertEqual(views[0]["exit_split"], {"won": -35700000, "other": -19500000, "rounding": 0})
        for v in views:
            split = v["exit_split"]
            self.assertEqual(sum(split.values()), v["weighted_delta"])
            self.assertEqual(split["won"], sum(d["amount"] for d in v["drivers"] if d["key"] == "won"))
        self.assertEqual(summarize({}, ALL, [])["exit_split"]["other"], 0)

    def test_due_list_includes_pipeline_and_preserves_priority_rule(self):
        d = demo()
        due = {oid: y for oid, (_, y) in d["records"].items() if y and y["due_without_step"]}
        self.assertEqual(set(due), {"DEAL-009", "DEAL-019", "DEAL-024"})
        self.assertEqual(sum(r["amount"] for r in due.values()), 183000000)
        self.assertFalse(due["DEAL-009"]["high"])
        self.assertTrue(due["DEAL-019"]["high"])
        self.assertEqual(due["DEAL-009"]["category"], "Pipeline")

    def test_due_date_boundaries(self):
        now = date(2026, 12, 14)
        for days in (-1, 0, 14, 30, 31):
            for status in ("open", "won", "lost"):
                for step in (True, False):
                    row = dict(status=status, close_date=now+timedelta(days=days))
                    self.assertEqual(due_without_step(row, {"next_step_present": step}, now),
                                     status == "open" and not step and days in (0, 14, 30))

    def test_scale_preserves_market_and_driver_totals(self):
        large = demo(scale=True)
        base = demo()
        self.assertEqual(len(large["records"]), 21000)
        self.assertEqual(len(large["views"]), 107)
        for small, big in zip(base["views"][:7], large["views"][:7]):
            self.assertEqual(small["name"], big["name"])
            self.assertEqual([(r["key"], r["ticks"] * 750, r["count"] * 750)
                              for r in small["drivers"]],
                             [(r["key"], r["ticks"], r["count"]) for r in big["drivers"]])

    def test_interactions_equal_average_of_both_update_orders(self):
        rng = Random(1729)
        for _ in range(1000):
            a, b = (rng.randrange(10**12) for _ in range(2))
            p, q = (rng.randrange(100000001) for _ in range(2))
            old, new = dict(amount=a, rate=p), dict(amount=b, rate=q)
            values = attribute(old, new)
            initial, size_first, rate_first, final = (
                Fraction(x * y, 100000000) for x, y in [(a, p), (b, p), (a, q), (b, q)])
            self.assertEqual(Fraction(values["size"], TICKS),
                             ((size_first - initial) + (final - rate_first)) / 2)
            self.assertEqual(Fraction(values["rate"], TICKS),
                             ((rate_first - initial) + (final - size_first)) / 2)
            self.assertEqual(Fraction(sum(values.values()), TICKS), final - initial)
            self.assertEqual(attribute(new, old), {k: -v for k, v in values.items()})

    def test_transfers_have_local_effect_only(self):
        views = demo()["views"]
        effects = {(v["kind"], v["name"], r["id"]): r["effects"]
                   for v in views for r in v["rows"]}
        for oid, kind, before, after, value in [
            ("DEAL-011", "owner", "REP-C", "REP-D", 220000),
            ("DEAL-012", "market", "Bahrain", "United Arab Emirates", 112500),
        ]:
            self.assertEqual(effects[*ALL, oid], {})
            self.assertEqual(effects[kind, before, oid], {"out": -value * 100 * TICKS})
            self.assertEqual(effects[kind, after, oid], {"in": value * 100 * TICKS})

    def test_incomplete_probability_affects_only_relevant_scopes(self):
        old, new = self.captures()
        new[3]["DEAL-001"]["probability"] = None
        result = build(old, new)
        blocked = [v for v in result["views"] if v["drivers"] is None]
        self.assertEqual({v["name"] for v in blocked},
                         {"All markets", "REP-A", "United Arab Emirates"})
        for v in blocked:
            self.assertIsNone(v["weighted_delta"])
            self.assertIsNone(v["exit_split"])
            self.assertIsNone(v["end"]["weighted"])
            self.assertIsNotNone(v["start"]["weighted"])
        new[3]["DEAL-001"]["probability"] = "0"
        self.assertIsNotNone(build(old, new)["views"][0]["weighted_delta"])

    def test_half_cent_display_rounding_is_explicit(self):
        deal = dict(status="open", market="Oman", owner="A", amount=1, rate=rate("50"), high=False)
        records = {"a": [deal, None], "b": [deal, dict(deal, status="lost")]}
        v = summarize(records, ALL, sorted(records))
        self.assertEqual(v["weighted_delta"], -1)
        self.assertEqual([d["amount"] for d in v["drivers"]], [-1, -1])
        self.assertEqual(v["rounding"], 1)
        self.assertEqual(rounded(TICKS // 2), 1)
        self.assertEqual(rate("0.000001"), 1)
        with self.assertRaises(ValueError):
            rate("0.0000001")

    def test_no_change_and_empty_scope(self):
        self.assertEqual(summarize({}, ALL, [])["drivers"], [])
        before, _ = self.captures()
        after = (dict(before[0], as_of="2026-12-16"), *before[1:])
        result = build(before, after)
        self.assertTrue(all(v["drivers"] == [] for v in result["views"]))
        self.assertEqual(result["views"][0]["weighted_delta"], 0)

    def test_reject_incomparable_inputs(self):
        old, new = self.captures()
        with self.assertRaisesRegex(ValueError, "strictly later"):
            build(new, old)
        new[0]["currency"] = "USD"
        with self.assertRaisesRegex(ValueError, "currency mismatch|currency must match"):
            build(old, new)

    def test_tampered_inputs_rejected(self):
        path = demo_capture(self.root, False)
        for name in ("advanced_fields.json", "commercial_details.csv",
                     "opportunities.csv", "commercial_summary.json"):
            f = path / name
            original = f.read_bytes()
            f.write_bytes(original + b" ")
            with self.assertRaisesRegex(ValueError, "hash mismatch"):
                read_capture(path)
            f.write_bytes(original)

    def test_payload_escapes_untrusted_ids_and_preserves_large_amounts(self):
        d = demo()
        d["records"]["DEAL-001"][0].update(owner="</script><script>window.hacked=1</script>",
                                            amount=10**18 + 1)
        html = render(d)
        self.assertNotIn("</script><script>window.hacked", html)
        self.assertIn('"1000000000000000001"', html)
        self.assertNotIn("https://", html)

    def test_local_cli_requires_confirmation_and_refuses_overwrite(self):
        inputs = ["--previous-snapshot", str(demo_capture(self.root, False)),
                  "--current-snapshot", str(demo_capture(self.root, True)),
                  "--output", str(self.root / "report")]
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            for args in (inputs, ["--demo", *inputs]):
                with self.assertRaises(SystemExit):
                    main(args)
            self.assertFalse((self.root / "report").exists())
            args = [*inputs, "--confirm-comparable-captures"]
            self.assertEqual(main(args), 0)
            ledger = self.root / "report" / "ledger.json"
            self.assertEqual(json.loads(ledger.read_text())["source"],
                             "operator_confirmed_synthetic_captures")
            with self.assertRaises(SystemExit):
                main(args)

    def test_published_demo_stays_current(self):
        sample = Path(__file__).resolve().parents[1] / "examples/v2/pipeline-review.html"
        # Source digests may differ with OS-native newlines, compare on release CI.
        import os
        if os.linesep == "\n":
            self.assertEqual(sample.read_text(encoding="utf-8"), render(dict(demo(), source="offline_demo")))
