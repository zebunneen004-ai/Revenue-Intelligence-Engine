"""Local Ollama query planner; no paid provider or cloud fallback."""
from __future__ import annotations

import json
from urllib.request import Request, build_opener, ProxyHandler
from urllib.error import URLError

from ..grounded_query import QUESTIONS
from ..query_policy import precheck, scope_mismatch, policy_decline
from .llm_router import INSTRUCTIONS, SCHEMA, validate_plan, NoRedirect, MAX_RESPONSE

MODELS = ("qwen3:1.7b", "qwen3:4b", "qwen3:4b-instruct", "qwen3:8b")
ENDPOINT = "http://127.0.0.1:11434/api/chat"


def request_plan(model, question, *, schema=SCHEMA, instructions=INSTRUCTIONS):
    if model not in MODELS:
        raise ValueError("Only allowlisted local model tags are supported")
    body = {"model":model, "stream":False, "think":False,
            "format":schema, "options":{"temperature":0,"num_ctx":4096,"num_predict":400},
            "messages":[{"role":"system","content":instructions+"\nSchema: "+json.dumps(schema)},
                        {"role":"user","content":question}]}
    # The dedicated instruction-only model does not need a thinking-mode toggle.
    if model == "qwen3:4b-instruct":
        body.pop("think")
    request = Request(ENDPOINT, data=json.dumps(body).encode("utf-8"),
                      headers={"Content-Type":"application/json"},method="POST")
    # Explicitly ignore system proxy configuration and reject redirects.
    with build_opener(ProxyHandler({}), NoRedirect()).open(request,timeout=180) as response:
        raw=response.read(MAX_RESPONSE+1)
    if len(raw)>MAX_RESPONSE:
        raise ValueError("Response too large")
    obj=json.loads(raw)
    if obj.get("done") is not True or obj.get("done_reason") not in ("stop",None) or obj.get("model")!=model:
        raise ValueError("Incomplete or unexpected local model response")
    msg=obj["message"]
    if msg.get("role")!="assistant" or msg.get("tool_calls"):
        raise ValueError("Unexpected local response")
    return json.loads(msg["content"])


class LocalRouter:
    local_only = True

    def __init__(self, model="qwen3:4b", transport=request_plan):
        if model not in MODELS:
            raise ValueError("Unsupported local model")
        self.model=model
        self._transport=transport

    def ask(self, analyst, question):
        """Automatic execution for controlled synthetic benchmarks, not the browser."""
        return self._route(analyst, question, proposal_only=False)

    def propose(self, analyst, question):
        """Prepare a validated query for explicit user review."""
        return self._route(analyst, question, proposal_only=True)

    def _route(self, analyst, question, *, proposal_only):
        normalized=" ".join(question.strip().casefold().rstrip("?").split())
        if normalized in QUESTIONS:
            return {**analyst.ask(question),"interpreter":"offline exact match","routing_path":"offline_exact"}
        if not question.strip() or len(question)>1000:
            return {**analyst.unavailable("Question must contain 1–1000 characters."),"interpreter":"input validation","routing_path":"input_validation"}
        reason = precheck(question)
        if reason:
            return policy_decline(analyst, reason)
        try:
            plan=validate_plan(self._transport(self.model, question))
            if plan is None:
                result=analyst.unavailable("This question needs data, context or an analytical operation that is not supported yet. Try one specific open-pipeline or review question.")
            else:
                mismatch = scope_mismatch(question, plan)
                if mismatch:
                    return policy_decline(analyst, mismatch, after_model=True)
                result=analyst.propose(plan) if proposal_only else analyst.query(plan)
            return {**result,"interpreter":("AI query suggestion; review required" if proposal_only and result["status"]=="confirmation_required" else "Local AI ("+self.model+"); validated local calculation"),"routing_path":"model"}
        except (URLError,OSError,ValueError,TypeError,KeyError,ArithmeticError,AttributeError):
            return {**analyst.unavailable("Local AI interpretation could not be completed or validated. Check that Ollama is running and the selected model is installed, or use predefined questions or structured filters."),"interpreter":"Local AI unavailable; no external fallback","routing_path":"model_error"}
