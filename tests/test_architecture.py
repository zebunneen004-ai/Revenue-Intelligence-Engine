"""Keep the reports independent of the experimental assistant and of heavy dependencies."""
import ast
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PACKAGE = SRC / "revenue_engine"


def imported(path):
    """Yield absolute names for every import, including those inside functions."""
    package = path.relative_to(SRC).parent.parts
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = ".".join(package[:len(package) - node.level + 1]) if node.level else ""
            module = ".".join(filter(None, (base, node.module)))
            yield module
            yield from (f"{module}.{a.name}" for a in node.names)


def test_import_scan_sees_the_assistant():
    names = set(imported(PACKAGE / "assistant/analyst_workspace.py"))
    assert "revenue_engine.assistant.local_router" in names
    assert "revenue_engine.lead_workspace" in names


def test_core_never_imports_the_assistant():
    offenders = {p.name for p in PACKAGE.glob("*.py")
                 if any(n.startswith("revenue_engine.assistant") for n in imported(p))}
    assert not offenders


def test_offline_reports_need_only_the_standard_library():
    code = ("import sys, revenue_engine.pipeline_review, revenue_engine.review_html,"
            " revenue_engine.forecast_ranges, revenue_engine.forecast_ranges_html;"
            "print(sorted({'numpy','pandas','scipy','sklearn','yaml','matplotlib','plotly'} & set(sys.modules)))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                         env={**os.environ, "PYTHONPATH": str(SRC)})
    assert out.stdout.strip() == "[]"


def test_version_is_the_same_everywhere():
    import tomllib
    import revenue_engine
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert revenue_engine.__version__ == project["version"]
