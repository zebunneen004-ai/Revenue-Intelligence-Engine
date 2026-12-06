"""Explicit historical analyst requests on a prevalidated snapshot pair."""
from collections import Counter
from .commercial_brief import money
from .leadership_brief import render
from .query_policy import normalize
from .weekly_movement import LABELS

QUESTION = "Give me the pipeline movement overview"
QUESTIONS = {QUESTION.casefold(), "show pipeline movement", "give me the sales overview between snapshots"}

def is_history_question(question):
    return normalize(question).rstrip("?.").strip() in QUESTIONS

def history_answer(analyst, history):
    if history is None:
        return {**analyst.unavailable("A historical overview requires two comparable opportunity captures. Start the workspace with a previous snapshot."),
                "interpreter":"Historical scope validation"}
    m = history["movement"]
    currency = m["currency"]
    cash = lambda v: money(v, currency)
    moves = m["movement_cents"]
    gross = sum(moves[k] for k in ("newly_observed_open", "reopened", "amount_increase"))
    counts = Counter(row["movement"] for row in m["evidence"])
    rows = [{"label":LABELS[k], "count":counts[k], "change":cash(v)} for k,v in moves.items()]
    return {"status":"ok","source":history["source"],"as_of":m["current_date"],"currency":currency,
            "query":{"historical_overview":{"previous_date":m["previous_date"],"current_date":m["current_date"],"scope":m["scope"]}},
            "answer":f"Open pipeline moved from {cash(m['opening_pipeline_cents'])} to {cash(m['closing_pipeline_cents'])}, a net change of {cash(m['net_change_cents'])}. Observed positive endpoint movements total {cash(gross)}. This does not establish newly created pipeline.",
            "interpreter":"Deterministic snapshot reconciliation",
            "history":{"previous_date":m["previous_date"],"current_date":m["current_date"],
                       "days":history["days_between_captures"],"rows":rows,
                       "opening":cash(m["opening_pipeline_cents"]),"closing":cash(m["closing_pipeline_cents"]),
                       "net":cash(m["net_change_cents"]),"gross":cash(gross),
                       "brief":render(history).replace("Gross open-pipeline additions total", "Observed positive endpoint movements total").replace("Opportunity IDs and movement amounts are in leadership_brief.json.", "Opportunity IDs and movement amounts are in the supporting evidence sections."),"review_change":history.get("review_change"),"forecast_evidence":history["commit_best_case"]["evidence"],
                       "close_date_pushes":history["close_date_pushes"],"observed_closures":history["observed_open_to_closed"]},
            "evidence":m["evidence"],"limitations":history["limitations"]+m["warnings"]+
                ["Observed positive endpoint movements are not transaction-level gross additions; intermediate movements are not captured.",
                 "No newly created opportunity or meeting conversion metric is available."]}
