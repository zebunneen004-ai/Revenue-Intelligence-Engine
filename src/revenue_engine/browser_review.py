"""Build the single-file browser tool and its sample CRM exports."""
import argparse
import csv
import io
import json
from pathlib import Path

from .pipeline_review import demo
from .review_html import PAGE

WEB = Path(__file__).with_name("web")
HEADERS = ("Opportunity ID", "Opportunity Owner", "Billing Country", "Stage", "Amount",
           "Probability (%)", "Forecast Category", "Close Date", "Next Step")
DATES = ("2026-12-07", "2026-12-14")


def samples():
    """Write the demo's fictional deals the way a CRM report usually exports them."""
    records = demo()["records"]
    out = []
    for side, day in enumerate(DATES):
        text = io.StringIO()
        writer = csv.writer(text, lineterminator="\r\n")
        writer.writerow(HEADERS)
        for oid, pair in records.items():
            d = pair[side]
            if d is None:
                continue
            y, m, dd = d["close"].split("-")
            stage = {"won": "Closed Won", "lost": "Closed Lost"}.get(d["status"], "Proposal")
            writer.writerow([oid, d["owner"], d["market"], stage, f"AED {d['amount'] / 100:,.2f}",
                             f"{d['rate'] // 1_000_000}%", d["category"], f"{dd}/{m}/{y}",
                             "Follow-up agreed" if d["next"] else ""])
        text.write("\r\nConfidential Information - Do Not Distribute\r\n")
        out.append({"name": f"pipeline-{day}.csv", "text": text.getvalue()})
    return out


def page(files=None):
    embed = lambda value: json.dumps(value, ensure_ascii=False).replace("<", r"\u003c")
    engine = (WEB / "csv_review.js").read_text(encoding="utf-8")
    if "</script" in engine.lower():
        raise ValueError("The engine cannot be embedded safely")
    assets = embed({"report": PAGE, "samples": files or samples()})
    return (WEB / "page.html").read_text(encoding="utf-8").replace("__ASSETS__", assets).replace("__ENGINE__", engine)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("docs/compare.html"))
    parser.add_argument("--samples", type=Path, default=Path("examples/crm-exports"))
    args = parser.parse_args(argv)
    files = samples()
    args.samples.mkdir(parents=True, exist_ok=True)
    for f in files:
        (args.samples / f["name"]).write_bytes(f["text"].encode("utf-8"))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(page(files), encoding="utf-8", newline="\n")
    print("Saved", args.output, "and", len(files), "sample exports")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
