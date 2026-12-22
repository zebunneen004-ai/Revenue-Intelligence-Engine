"""Allowlisted, offline commercial query tools for a future language-model analyst."""
from __future__ import annotations

import argparse
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import json
import re
from operator import gt, ge, lt, le, eq
from pathlib import Path

from .advanced_commercial import probability
from .commercial_brief import load_commercial, verified_bytes, money
from .commercial_risk import assess

METRICS = ("open_pipeline", "weighted_pipeline", "review_queue", "duplicate_screen")
PERIODS = ("all", "current_month_remaining", "next_calendar_month", "next_90_days", "past_due")
ADVANCED_FILTERS = ("probability_operator", "probability_threshold", "next_step")
PROBABILITY_OPERATORS = {"gt":gt,"gte":ge,"lt":lt,"lte":le,"eq":eq}
FILTERS = ("market", "forecast_category", "opportunity_type", "owner_id", "period", "priority", "flag")+ADVANCED_FILTERS

def threshold_value(value):
    # Bounded decimal string; no exponent, floats, bools or non-finite values.
    if not isinstance(value,str) or not re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{1,6})?",value):
        raise ValueError("Probability threshold must be a decimal string from 0 to 100")
    return probability(value)

QUESTIONS = {
    "what is our open pipeline": {"metric":"open_pipeline"},
    "what is our weighted pipeline": {"metric":"weighted_pipeline"},
    "which opportunities should i prioritise": {"metric":"review_queue","priority":"high"},
    "which opportunities should i prioritize": {"metric":"review_queue","priority":"high"},
    "how much pipeline is closing in the next 90 days": {"metric":"open_pipeline","period":"next_90_days"},
    "what is our commit pipeline this month": {"metric":"open_pipeline","forecast_category":"Commit","period":"current_month_remaining"},
    "are there any potential duplicates": {"metric":"duplicate_screen"},
    "which opportunities are overdue": {"metric":"review_queue","flag":"past_due"},
}

class Analyst:
    def __init__(self, manifest, summary, details, advanced):
        self.risk = assess(manifest, summary, details, advanced)
        self.day = date.fromisoformat(manifest["as_of"])
        self.currency = manifest["currency"]
        self.rows = [r.copy() for r in details if r["status"] == "open"]
        self.advanced = {k:v.copy() for k,v in advanced.items()}
        self.review = {r["opportunity_id"]:r for r in self.risk["queue"]}
        self.allowed = {k:sorted({r[k] for r in self.rows}) for k in ("market","forecast_category","opportunity_type","owner_id")}
        self.allowed["forecast_category"] = sorted(set(self.allowed["forecast_category"]) | {"Commit","Best Case","Pipeline"})
        self.allowed.update(period=list(PERIODS),priority=["high","medium","routine"],
                            flag=["past_due","missing_next_step","unclassified","possible_duplicate"])

    @classmethod
    def from_snapshot(cls, folder):
        m,s,rows = load_commercial(folder)
        a = json.loads(verified_bytes(Path(folder),"advanced_fields.json",m,"advanced_fields_sha256"))
        return cls(m,s,rows,a)

    def base(self, query):
        return {"source":"verified_synthetic_salesforce_snapshot","as_of":self.day.isoformat(),
                "currency":self.currency,"query":query}

    def unavailable(self, reason):
        return {**self.base(None),"status":"unavailable","answer":reason,
                "evidence":[],"limitations":["Only supported questions about the saved snapshot are answered."]}

    def validate_query(self, query):
        if not isinstance(query, dict) or set(query)-({"metric"}|set(FILTERS)):
            raise ValueError("Unknown query field")
        metric = query.get("metric")
        if metric not in METRICS:
            raise ValueError("Unsupported metric")
        advanced = set(ADVANCED_FILTERS) & query.keys()
        if advanced and metric not in ("open_pipeline","weighted_pipeline"):
            raise ValueError("Advanced filters require open or weighted pipeline")
        pair={"probability_operator","probability_threshold"}
        if advanced & pair and not pair <= advanced:
            raise ValueError("Probability operator and threshold must be supplied together")
        if pair <= advanced:
            op=query["probability_operator"]
            if not isinstance(op,str) or op not in PROBABILITY_OPERATORS:
                raise ValueError("Unsupported probability operator")
            threshold_value(query["probability_threshold"])
        if "next_step" in advanced and query["next_step"] not in ("present","missing"):
            raise ValueError("Next-step filter must be present or missing")
        for k,v in query.items():
            if k != "metric" and k not in ADVANCED_FILTERS and (not isinstance(v,str) or v not in self.allowed[k]):
                raise ValueError("Unsupported filter: "+k)
        if metric == "duplicate_screen" and len(query) != 1:
            raise ValueError("Duplicate screening supports full snapshot only")
        if metric != "review_queue" and ({"priority","flag"} & query.keys()):
            raise ValueError("Priority and flag filters require review_queue")

    def propose(self, query):
        """Validate available scope without calculating or returning any financial result."""
        self.validate_query(query)
        return {**self.base(dict(query)), "status":"confirmation_required",
                "answer":"AI suggested a query. Check the metric and every filter before running it.",
                "evidence":[],
                "limitations":["This is an unverified interpretation, not an answer.",
                               "Billing country is not sales territory. The saved snapshot is synthetic.",
                               "Reject or use structured filters if the scope does not match the question."]}

    def query(self, query):
        self.validate_query(query)
        metric = query["metric"]
        if metric == "duplicate_screen":
            d=self.risk["duplicate_screen"]
            return {**self.base(query),"status":"ok","answer":
                f"Exact-key screening found {d['candidate_group_count']} candidate groups involving {d['candidate_opportunity_count']} opportunities. Reported pipeline remains {money(d['reported_pipeline_minor_units'],self.currency)}.",
                "metrics":d,"evidence":self.risk["possible_duplicate_groups"],
                "limitations":["Matches are not confirmed duplicates; contact and product identity are unavailable. No matches do not rule out duplicates. No records are excluded."]}
        rows = self.rows
        for k in ("market","forecast_category","opportunity_type","owner_id"):
            if k in query:
                rows = [r for r in rows if r[k]==query[k]]
        def next_month(d):
            return date(d.year+(d.month==12),d.month%12+1,1)
        nxt=next_month(self.day)
        period=query.get("period","all")
        def date_matches(r):
            d=r["close_date"]
            return (period=="all" or (period=="current_month_remaining" and self.day<=d<nxt)
                or (period=="next_calendar_month" and nxt<=d<next_month(nxt))
                or (period=="next_90_days" and self.day<=d<self.day+timedelta(days=90))
                or (period=="past_due" and d<self.day))
        rows=[r for r in rows if date_matches(r)]
        if "next_step" in query:
            desired=query["next_step"]=="present"
            rows=[r for r in rows if self.advanced[r["opportunity_id"]]["next_step_present"] is desired]
        if "probability_operator" in query:
            threshold=threshold_value(query["probability_threshold"])
            op=PROBABILITY_OPERATORS[query["probability_operator"]]
            candidates=[(r,probability(self.advanced[r["opportunity_id"]]["probability"])) for r in rows]
            unknown=sum(p is None for _,p in candidates)
            if unknown:
                # An unknown probability may satisfy the threshold: do not report a partial total as exact.
                return {**self.unavailable(f"Probability-filtered total is unavailable: {unknown} of {len(candidates)} otherwise matching opportunities have no recorded probability."),
                        "query":dict(query),"metrics":{"candidate_count":len(candidates),"missing_probability_count":unknown},
                        "limitations":["Unknown probability prevents exact threshold membership. No partial pipeline total is reported."]}
            rows=[r for r,p in candidates if op(p,threshold)]
        if metric=="review_queue":
            rows=[r for r in rows if r["opportunity_id"] in self.review]
            if "priority" in query:
                rows=[r for r in rows if self.review[r["opportunity_id"]]["priority"]==query["priority"]]
            if "flag" in query:
                rows=[r for r in rows if query["flag"] in self.review[r["opportunity_id"]]["flags"]]
        total=sum(r["amount_minor_units"] for r in rows)
        evidence=[]
        weighted=Decimal(0)
        covered=0
        for r in sorted(rows,key=lambda x:(-x["amount_minor_units"],x["opportunity_id"])):
            oid=r["opportunity_id"]
            p=probability(self.advanced[oid]["probability"])
            if p is not None:
                weighted+=Decimal(r["amount_minor_units"])*p/100
                covered+=1
            item={k:r[k] for k in ("opportunity_id","market","owner_id","forecast_category","opportunity_type","amount_minor_units")}
            item["close_date"]=r["close_date"].isoformat()
            if metric=="weighted_pipeline" or "probability_operator" in query:
                item["probability"]=str(p) if p is not None else None
            if "next_step" in query:
                item["next_step_present"]=self.advanced[oid]["next_step_present"]
            if metric=="review_queue":
                item.update({k:self.review[oid][k] for k in ("priority","flags","actions")})
            evidence.append(item)
        metrics={"count":len(rows),"amount_minor_units":total}
        limitations=["Saved synthetic snapshot, not live data. Billing country is not sales territory."]
        if period!="all":
            limitations.append("Current month excludes overdue; next 90 days includes today through day 89.")
        if "probability_operator" in query:
            limitations.append("Threshold uses the recorded CRM probability in percent (0–100), not a model estimate.")
        if "next_step" in query:
            limitations.append("Next-step filter uses recorded nonblank presence only, not next-step quality or activity history.")
        if metric=="weighted_pipeline":
            metrics["weighted_minor_units"]=int(weighted.quantize(Decimal("1"),rounding=ROUND_HALF_UP)) if covered==len(rows) else None
            metrics["probability_covered_count"]=covered
            answer=(f"Weighted pipeline is {money(metrics['weighted_minor_units'],self.currency)} across {len(rows)} matching open opportunities."
                    if metrics["weighted_minor_units"] is not None else f"Weighted total is unavailable: {covered} of {len(rows)} matching records have a probability.")
            limitations.append("CRM probabilities are not a calibrated revenue forecast.")
        elif metric=="review_queue":
            answer=f"{len(rows)} unique matching review opportunities represent {money(total,self.currency)} of open pipeline."
            limitations.append("Review flags are operational rules, not estimated losses or evidence of inactivity.")
        else:
            answer=f"Matching open pipeline is {money(total,self.currency)} across {len(rows)} opportunities."
            limitations.append("Unweighted open deal value, not booked revenue.")
        return {**self.base(query),"status":"ok","answer":answer,"metrics":metrics,"evidence":evidence,"limitations":limitations}

    def ask(self, question):
        # Exact supported phrases only. Do not guess missing filters or intent.
        key=" ".join(question.strip().casefold().rstrip("?").split())
        if key not in QUESTIONS:
            return self.unavailable("This question is not supported by the current offline question interpreter. No answer was inferred. Use a supported question or an explicit structured query.")
        return self.query(dict(QUESTIONS[key]))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--demo",action="store_true")
    mode.add_argument("--question")
    mode.add_argument("--query",help="Allowlisted JSON query")
    args=p.parse_args()
    try:
        a=Analyst.from_snapshot(args.snapshot)
        if args.demo:
            answers=[a.ask(q) for q in ("what is our open pipeline","what is our weighted pipeline",
                "which opportunities should i prioritise","how much pipeline is closing in the next 90 days",
                "what is our commit pipeline this month","are there any potential duplicates","what was our revenue last week")]
        else:
            answers=[a.ask(args.question) if args.question is not None else a.query(json.loads(args.query))]
        out=args.snapshot/"analyst_answers.json"
        out.write_text(json.dumps(answers,indent=2)+"\n",encoding="utf-8")
        for result in answers:
            print(result["status"].upper(), " | ", result["answer"])
            print("  Source:",result["as_of"],"(GST); evidence entries:",len(result["evidence"]))
        print("Saved full evidence:",out.resolve())
        return 0
    except (ValueError,OSError,KeyError,TypeError,ArithmeticError) as exc:
        print("Analyst query failed:",exc)
        return 1


if __name__=="__main__":
    raise SystemExit(main())
