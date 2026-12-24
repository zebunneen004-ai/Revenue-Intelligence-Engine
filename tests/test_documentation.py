"""Check documentation links, and recompute the headline figures from archived data."""
import csv
from pathlib import Path
import re
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
RAW = "https://github.com/zebunneen004-ai/Revenue-Intelligence-Engine/raw/refs/heads/main/"
LINK = re.compile(r"\]\(([^)\s]+)\)")


def documents():
    skip = {"build", ".git", ".venv", "node_modules"}
    return [p for p in ROOT.rglob("*.md") if not skip & set(p.relative_to(ROOT).parts)]


def test_links_point_to_files_that_exist():
    broken = []
    for doc in documents():
        for url in LINK.findall(doc.read_text(encoding="utf-8")):
            if url.startswith(RAW):
                target = ROOT / url[len(RAW):]
            elif re.match(r"[a-z]+:|#", url):
                continue
            else:
                target = doc.parent / url.split("#")[0]
            if not target.exists():
                broken.append(f"{doc.relative_to(ROOT)} -> {url}")
    assert not broken


def test_every_document_is_listed_in_the_index():
    index = ROOT / "docs/README.md"
    listed = {(index.parent / u.split("#")[0]).resolve() for u in LINK.findall(index.read_text(encoding="utf-8"))}
    missing = {p.name for p in (ROOT / "docs").rglob("*.md") if p != index and p.resolve() not in listed}
    assert not missing


def test_readme_slowdown_figures():
    """Recompute the README table with a separate implementation of the 80% range."""
    series = {}
    with (ROOT / "results/range_stress/weekly.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            series.setdefault((r["scenario"], r["seed"]), []).append((int(r["stage_fils"]), int(r["actual_fils"])))
    coverage, forecast, actual = {}, {}, {}
    for (scenario, _), weeks in series.items():
        errors = [abs(y - p) for p, y in weeks]
        inside = []
        for i in range(34, 60):  # from 3 April 2026; results take nine Fridays to mature
            known = sorted(errors[:i - 8])
            inside.append(errors[i] <= known[-(-(len(known) + 1) * 4 // 5) - 1])
        coverage.setdefault(scenario, []).append(mean(inside))
        forecast.setdefault(scenario, []).extend(p for p, _ in weeks[34:])
        actual.setdefault(scenario, []).extend(y for _, y in weeks[34:])
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    pct = lambda s: f"{100 * mean(coverage[s]):.1f}%"
    aed = lambda d, s: f"AED {mean(d[s]) / 1e8:.2f}M"
    assert f"| **{pct('stable')}** | **{pct('shift')}** |" in text
    assert f"| Average forecast | {aed(forecast, 'stable')} | {aed(forecast, 'shift')} |" in text
    assert f"| Average actual revenue | {aed(actual, 'stable')} | {aed(actual, 'shift')} |" in text
    over = 100 * (mean(forecast["shift"]) / mean(actual["shift"]) - 1)
    assert f"about {over:.0f}% too high" in text
    stable = coverage["stable"]
    assert f"from {100 * min(stable):.0f}% to {100 * max(stable):.0f}%" in text
    assert f"{sum(c < 0.8 for c in stable)} of 20 fell below 80%" in text


def test_formulas_avoid_syntax_that_github_breaks():
    """Outside math blocks, GitHub strips the backslash from spacing commands such as \\, and \\!."""
    broken = []
    for doc in documents():
        source = doc.read_text(encoding="utf-8")
        # "<H" is read as an HTML tag even inside a math block; \\lt is safe.
        for block in re.findall(r"```math\n(.*?)```", source, flags=re.S):
            broken += [f"{doc.name}: {m}" for m in re.findall(r"<[A-Za-z]", block)]
        text = re.sub(r"```.*?```", "", source, flags=re.S)
        broken += [f"{doc.name}: {m}" for m in re.findall(r"\$[^$\n]*\\[,;!][^$\n]*\$", text)]
        broken += [f"{doc.name}: $$" for _ in re.findall(r"\$\$", text)]
    assert not broken


def test_the_simple_average_quoted_in_the_readme():
    """A plain average of the two best rivals, scored with the contest's own rule."""
    import csv
    import sys
    import tempfile
    import numpy as np
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    import contest_study as contest
    with (root / "results/method_contest/forecasts.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f, strict=True))
    for r in rows:
        r["pace"] = (float(r["pace"]) + float(r["chain_recent"])) / 2
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "average.csv"
        with path.open("w", encoding="utf-8", newline="") as f:
            out = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
            out.writeheader()
            out.writerows(rows)
        actual, error, *_ = contest.load(path)
    score = 100 * contest.score(actual, error, np.arange(len(actual)))[contest.METHODS.index("pace")]
    for page in ("README.md", "docs/method-contest.md"):
        assert f"scores {score:.1f}%" in (root / page).read_text(encoding="utf-8")
