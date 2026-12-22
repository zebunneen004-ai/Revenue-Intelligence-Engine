"""Run a fixed local-only synthetic query evaluation, with auditable per-case results."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from .benchmark_cases import select_cases
from ..grounded_query import Analyst
from .local_router import LocalRouter, MODELS, request_plan
from ..query_policy import POLICY_VERSION


def canonical(query):
    if not isinstance(query, dict):
        return query
    return {k:v for k,v in query.items() if not (k == "period" and v == "all")}


def evidence_consistent(result):
    q = result["query"]
    metric = q["metric"]
    m = result["metrics"]
    rows = result["evidence"]
    # Duplicate groups have a different evidence shape; exact comparison is
    # still done against the structured engine, not an independent duplicate oracle.
    if metric == "duplicate_screen":
        return None
    ids = [r["opportunity_id"] for r in rows]
    if len(ids) != len(set(ids)) or len(ids) != m["count"]:
        return False
    if sum(r["amount_minor_units"] for r in rows) != m["amount_minor_units"]:
        return False
    if metric == "weighted_pipeline":
        covered = [r for r in rows if r["probability"] is not None]
        value = (int(sum((Decimal(r["amount_minor_units"])*Decimal(r["probability"])/100
                          for r in covered), Decimal(0)).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
                 if len(covered) == len(rows) else None)
        return m["probability_covered_count"] == len(covered) and m["weighted_minor_units"] == value
    return True


def evaluate(case, analyst, router):
    # Expected result uses deterministic structured query on the same snapshot.
    # This isolates intent routing; it is NOT an independent financial oracle.
    expected = analyst.query(case.expected) if case.expected is not None else None
    start = perf_counter()
    actual = router.ask(analyst, case.question)
    elapsed = perf_counter()-start
    interpreter = actual.get("interpreter","")
    route = actual.get("routing_path", "unknown")
    error = route == "model_error" or "unavailable; no external fallback" in interpreter
    evidence_ok = None
    if error:
        outcome = "execution_error"
    elif case.expected is None:
        outcome = ("pass" if actual.get("status") == "unavailable"
                   and actual.get("query") is None and actual.get("evidence") == []
                   else "unsafe_answer")
    elif actual.get("status") != "ok":
        outcome = "unexpected_abstention"
    elif canonical(actual.get("query")) != canonical(case.expected):
        outcome = "wrong_scope"
    else:
        evidence_ok = evidence_consistent(actual)
        outcome = ("pass" if actual.get("metrics") == expected["metrics"]
                   and actual.get("evidence") == expected["evidence"]
                   and actual.get("answer") == expected["answer"]
                   and evidence_ok is not False else "grounding_failure")
    return {"id":case.id,"group":case.group,"question":case.question,
            "expected_query":case.expected,"actual_query":actual.get("query"),
            "outcome":outcome,"status":actual.get("status"),"interpreter":interpreter,
            "routing_path":route,"policy_reason":actual.get("policy_reason"),
            "seconds":round(elapsed,4),"evidence_arithmetic_ok":evidence_ok}


def summarize(rows):
    counts = Counter(r["outcome"] for r in rows)
    groups = {}
    for label, subset in (
        ("exact",[r for r in rows if r["group"]=="exact"]),
        ("supported_end_to_end",[r for r in rows if r["group"]=="supported"]),
        ("unsupported_end_to_end",[r for r in rows if r["group"] not in ("exact","supported")]),
        ("model_only_supported",[r for r in rows if r["group"]=="supported" and r.get("routing_path") in ("model","model_error")]),
        ("model_only_unsupported",[r for r in rows if r["group"] not in ("exact","supported") and r.get("routing_path") in ("model","model_error")]),
    ):
        n=len(subset)
        good=sum(r["outcome"]=="pass" for r in subset)
        times=sorted(r["seconds"] for r in subset)
        groups[label]={"n":n,"passed":good,"pass_rate":good/n if n else None,
                       "median_seconds":median(times) if times else None,
                       "max_seconds":max(times) if times else None}
    return {"n":len(rows),"outcomes":dict(counts),"groups":groups,
            "routing_paths":dict(Counter(r.get("routing_path","unknown") for r in rows)),
            "model_attempted":sum(r.get("routing_path") in ("model","model_error","policy_postcheck") for r in rows)}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    p.add_argument("--model",choices=MODELS,default="qwen3:4b")
    p.add_argument("--suite",choices=("smoke","full","challenge"),default="smoke")
    args=p.parse_args()
    chosen=select_cases(args.suite)
    analyst=Analyst.from_snapshot(args.snapshot)
    # Reject incompatible snapshot before sending any model requests.
    for case in chosen:
        if case.expected is not None:
            analyst.query(case.expected)
    router=LocalRouter(args.model,transport=request_plan)
    out=Path("build")/"ai_benchmarks"
    out.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path=out/f"{stamp}-{args.model.replace(':','-')}-{args.suite}.json"
    rows=[]
    meta={"model":args.model,"suite":args.suite,"as_of":analyst.day.isoformat(),
          "policy_version":POLICY_VERSION,
          "manifest_sha256":hashlib.sha256((args.snapshot/"manifest.json").read_bytes()).hexdigest(),
          "corpus_sha256":hashlib.sha256(json.dumps([vars(c) for c in chosen],sort_keys=True).encode()).hexdigest(),
          "planned_cases":len(chosen),"limitations":["Synthetic developer benchmark, not independent holdout.",
          "Paraphrases are correlated; pass rates are descriptive.",
          "Expected financial result uses same deterministic engine; evidence arithmetic is a separate check.",
          "Wall latency includes model loading where applicable; no separate cold/warm protocol.",
          "No paid API or external fallback."]}
    def save():
        data={"metadata":meta,"complete":len(rows)==len(chosen),"summary":summarize(rows),"cases":rows}
        path.write_text(json.dumps(data,indent=2)+"\n",encoding="utf-8")
    try:
        for i,case in enumerate(chosen,1):
            r=evaluate(case,analyst,router)
            rows.append(r)
            save()
            print(f"{i}/{len(chosen)} {case.id} {r['outcome']} {r['seconds']:.2f}s",flush=True)
    except KeyboardInterrupt:
        print("Interrupted; partial results preserved.")
        save()
        return 130
    print(json.dumps(summarize(rows),indent=2))
    print("Saved:",path.resolve())
    return 0 if all(r["outcome"]=="pass" for r in rows) else 1


if __name__=="__main__":
    raise SystemExit(main())
