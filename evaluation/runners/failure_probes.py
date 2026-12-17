"""Deterministic provider, persistence and replay probes. No remote calls."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from pydantic import SecretStr

from app.config import Settings
from app.engine import Engine, Offline
from app.extract import Extractor
from app.schema import Website, empty, normalize
from evaluation.metrics.extraction_metrics import performance


def run():
    settings=Settings(llm_provider="httpx",llm_model="mock-qualification",
                      relay_api_key=SecretStr("synthetic-private-marker"),llm_max_attempts=3)
    item=Website(submission_id="probe",form=dict(email="probe@example.test",
        message="I need a website in 15 days. Budget INR 80000."))
    valid=empty().model_copy(update=dict(need="website",intent="project",budget_inr=80000,timeline_days=15))
    success=valid.model_dump_json()
    # Responses and expected outcomes are deliberately independent of application error handling.
    plans=[
        ("invalid_credentials",[401],"authentication_failed",[]),
        ("forbidden",[403],"authentication_failed",[]),
        ("rate_limit",[429]*3,"rate_limited",[1,1]),
        ("retry_after_exceeds_timeout",["long_wait"],"rate_limited",[]),
        ("server_error",[500]*3,"service_error",[.1,.2]),
        ("unavailable",[503]*3,"service_error",[.1,.2]),
        ("timeout",["timeout"]*3,"timeout",[.1,.2]),
        ("connection",["connection"]*3,"connection_failure",[.1,.2]),
        ("empty_response",[""]*3,"invalid_output",[.1,.2]),
        ("invalid_json",["{"]*3,"invalid_output",[.1,.2]),
        ("missing_schema_fields",["{}"]*3,"invalid_output",[.1,.2]),
        ("wrong_type",[json.dumps({**valid.model_dump(),"budget_inr":"80000"})]*3,"invalid_output",[.1,.2]),
        ("unsupported_budget",[valid.model_copy(update={"budget_inr":999999}).model_dump_json()]*3,"unsupported_fact",[.1,.2]),
        ("unsupported_entity",[valid.model_copy(update={"company":"website"}).model_dump_json()]*3,"unsupported_fact",[.1,.2]),
        ("false_opt_out",[empty("opt_out").model_dump_json()]*3,"unsupported_fact",[.1,.2]),
        ("rate_limit_recovery",[429,success],None,[1]),
        ("schema_repair",["{}",success],None,[.1]),
        ("format_fallback",[422,success],None,[.1]),
        ("token_accounting",[success],None,[]),
    ]
    results=[]
    metas=[]
    for name,plan,last_error,waits in plans:
        calls=[]
        def reply(request):
            body=json.loads(request.content)
            calls.append(("response_format" in body,request.extensions["timeout"]["read"]))
            response=plan[len(calls)-1]
            if response=="timeout":
                raise httpx.ReadTimeout("synthetic-private-marker")
            if response=="connection":
                raise httpx.ConnectError("synthetic-private-marker")
            if response=="long_wait":
                return httpx.Response(429,headers={"Retry-After":"3600"})
            if type(response) is int:
                return httpx.Response(response,headers={"Retry-After":"1"} if response==429 else {},
                                      text="synthetic-private-marker")
            return httpx.Response(200,json={"choices":[{"message":{"content":response}}],
                                      "usage":{"prompt_tokens":11,"completion_tokens":7}})
        with TemporaryDirectory() as tmp, patch("app.extract.time.sleep") as sleep:
            engine=Engine(Path(tmp)/"probe.db",Extractor("v2","live",httpx.MockTransport(reply),settings=settings))
            record=engine.ingest(item)
            meta=next(h["detail"] for h in record["history"] if h["step"]=="extraction")
            with closing(sqlite3.connect(engine.path)) as db:
                errors=db.execute("SELECT stage,reason,attempts FROM errors").fetchall()
            replay=engine.ingest(item)
        actual_error=meta["errors"][-1] if meta.get("failed") else None
        conditions={
            "error":actual_error==last_error,
            "bounded_attempts":len(calls)==len(plan)==meta["attempts"],
            "backoff":[c.args[0] for c in sleep.call_args_list]==waits,
            "same_provider":meta["provider"]=="httpx" and meta["model"]=="mock-qualification",
            "format":all(native==(name!="format_fallback" or i==0) for i,(native,_) in enumerate(calls)),
            "timeout":all(t==settings.llm_timeout_seconds for _,t in calls),
            "escalation":record["status"]==("Review" if last_error else "Invited"),
            "outbox":len(record["messages"])==(0 if last_error else 1),
            "replay":replay["duplicate"]=="replay" and replay["messages"]==record["messages"],
            "queue":errors==([("llm",last_error,len(plan))] if last_error else []),
            "privacy":"synthetic-private-marker" not in json.dumps(record),
            "usage":meta["tokens_in"]==11*sum(r["tokens_in"] is not None for r in meta["attempt_log"])
                    and meta["tokens_out"]==7*sum(r["tokens_out"] is not None for r in meta["attempt_log"]),
        }
        metas.append(meta)
        results.append(dict(case=name,status="PASS" if all(conditions.values()) else "FAIL",
                            checks=conditions,expected_error=last_error,observed_error=actual_error,
                            attempts=len(calls),backoff_seconds=[c.args[0] for c in sleep.call_args_list],
                            route=record["decision"]["route"],retries=meta["retry_count"]))
    # Native SDK path: exercise construction, invocation arguments and usage translation.
    nvidia_cfg=Settings(nvidia_api_key=SecretStr("synthetic-test-only"))
    with patch("langchain_nvidia_ai_endpoints.ChatNVIDIA") as sdk:
        sdk.return_value.invoke.return_value=SimpleNamespace(content=success,usage_metadata={
            "input_tokens":17,"output_tokens":9},response_metadata={})
        output=Extractor("v2","live",settings=nvidia_cfg).qualify(normalize(item))
        kwargs=sdk.call_args.kwargs
        invocation=sdk.return_value.invoke.call_args.kwargs
        ok=(output.facts==valid and kwargs["model"]==nvidia_cfg.nvidia_model
            and kwargs["timeout"]==nvidia_cfg.llm_timeout_seconds
            and kwargs["temperature"]==nvidia_cfg.llm_temperature and not kwargs["usage_telemetry_enabled"]
            and invocation["response_format"]["json_schema"]["strict"]
            and output.meta["total_tokens"]==26)
        results.append(dict(case="nvidia_native_sdk_mock",status="PASS" if ok else "FAIL",attempts=output.meta["attempts"]))
    missing=Extractor("v2","live",settings=Settings()).qualify(normalize(item))
    ok=missing.meta["errors"]==["missing_credentials"] and missing.qualification.review_required
    results.append(dict(case="missing_credentials",status="PASS" if ok else "FAIL",attempts=missing.meta["attempts"]))
    with TemporaryDirectory() as tmp:
        path=Path(tmp)/"crm.db"
        writes=[]
        def fail():
            writes.append(1)
            raise sqlite3.OperationalError("synthetic-private-marker")
        engine=Engine(path, Extractor("v2","offline",settings=settings),write_hook=fail)
        try:
            engine.ingest(item)
        except Offline:
            pass
        queue=Path(str(path)+".queue")
        incident=json.loads(queue.read_text("utf8")) if queue.exists() else {}
        ok=(incident.get("attempts")==len(writes)==3 and not engine.summary()
            and "synthetic-private-marker" not in str(incident))
        engine.write_hook=lambda:None
        recovered=engine.ingest(item)
        ok=ok and engine.ingest(item)["duplicate"]=="replay" and len(recovered["messages"])==1
        results.append(dict(case="database_write_failure_and_redelivery",status="PASS" if ok else "FAIL",attempts=len(writes)))
    with TemporaryDirectory() as tmp:
        calls=[]
        def answer(request):
            calls.append(1)
            return httpx.Response(200,json={"choices":[{"message":{"content":success}}]})
        engine=Engine(Path(tmp)/"replay.db",Extractor("v2","live",httpx.MockTransport(answer),settings=settings))
        with ThreadPoolExecutor(max_workers=4) as executor:
            records=list(executor.map(engine.ingest,[item]*4))
        ok=(len(calls)==1 and sum(r["duplicate"]=="replay" for r in records)==3
            and len(engine.summary())==1 and all(len(r["messages"])==1 for r in records))
        results.append(dict(case="simultaneous_webhook_replay",status="PASS" if ok else "FAIL",
                            submissions=4,provider_calls=len(calls)))
    from evaluation.runners.disclosure_probe import run as disclosure_probe
    results.append(disclosure_probe())
    return dict(mode="MOCKED INFERENCE",cases=results,httpx_mock_performance=performance(metas))

