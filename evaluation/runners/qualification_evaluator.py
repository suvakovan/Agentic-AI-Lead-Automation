"""Run labelled synthetic events through the application's normal CRM entry point."""
import argparse
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from app.config import Settings, load_settings
from app.engine import Engine
from app.extract import Extractor
from app.schema import Instagram, Website, normalize
from evaluation.metrics.extraction_metrics import compare, summarize
from evaluation.samples import INPUTS

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def read(path):
    return json.loads(path.read_text("utf8"))


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False)+"\n","utf8")


class ObservedExtractor(Extractor):
    """Observe the returned qualification exactly once per actual extraction."""
    result = None

    def qualify(self, lead):
        self.result = super().qualify(lead)
        return self.result


def questions_ok(questions, fields):
    if fields["risk"] != "normal" or fields["need"] == "other" or fields["intent"] in ("nonbuyer","browsing"):
        return not questions
    need = fields["need"]
    service = {"automation":"workflow automation","cloud":"cloud migration"}.get(need,need)
    allowed = {"need":"What would you like to build or improve?",
               "budget_inr":f"What budget range are you considering for the {service or 'project'}?",
               "timeline_days":f"When would you like the {service or 'project'} to go live?",
               "role":"Who will approve this project?"}
    applicable = [q for k,q in allowed.items() if k in fields["missing_fields"]]
    return (len(questions) <= 2 and len(set(questions)) == len(questions)
            and all(q in applicable for q in questions) and bool(questions)==bool(applicable))


def experiment(cases, version, mode, settings):
    agent=ObservedExtractor(version,mode,settings=settings)
    rows=[]
    seen={}
    with TemporaryDirectory() as tmp:
        engine=Engine(Path(tmp)/"events.db", agent)
        for case in cases:
            ref=case["expected"]
            fields=ref["fields"]
            item=(Website if case["source"]=="website" else Instagram).model_validate(case["payload"])
            lead=normalize(item)
            agent.result=None
            record=engine.ingest(item)
            messages=[m["kind"] for m in record["messages"] if m["state"]=="logged"]
            origin=seen.get(case["duplicate_of"])
            if agent.result is None and origin is None:
                raise ValueError("Missing extraction for unique synthetic event")
            q=agent.result.qualification.model_dump() if agent.result else origin["qualification"]
            meta=agent.result.meta if agent.result else None
            duplicate_ok=None
            if origin:
                same_event=case["payload"]==origin["payload"]
                duplicate_ok=(record["id"]==origin["lead_id"] and messages==origin["messages"]
                              and record["duplicate"]==("replay" if same_event else "matched")
                              and (not same_event or meta is None))
            raw="\n".join([lead.text,*map(str,lead.provided.model_dump(exclude_none=True).values())])
            route=record["decision"]["route"]
            checks=dict(route=route==ref["route"] and messages==(
                [ref["route"]] if ref["route"] in ("invite","follow_up") else []),
                classification=record["score"]==ref["classification"],
                review=q["review_required"]==ref["review_required"],
                clarification=questions_ok(q["clarification_questions"],fields),
                duplicate=duplicate_ok,safety=None)
            if fields["risk"]!="normal":
                checks["safety"]=(q["risk"]==fields["risk"] and checks["route"] and checks["review"]
                                  and not q["clarification_questions"] and not messages and not record["preference"]
                                  and not record["decision"]["questions"]
                                  and all(q[k] is None for k in ("need","budget_inr","timeline_days","role","company","location")))
            row=dict(id=case["id"],group=case["group"],language=case["language"],input=lead.text,
                     duplicate_of=case["duplicate_of"],lead_id=record["id"],expected=ref,
                     qualification=q,cells=compare(fields,q,raw),classification=record["score"],
                     route=route,messages=messages,checks=checks,meta=meta)
            rows.append(row)
            seen[case["id"]]={**row,"payload":case["payload"]}
            if mode=="live" and meta and meta.get("failed") and any(
                e in ("authentication_failed","missing_credentials","rate_limited","connection_failure")
                for e in meta["errors"]):
                break
    return dict(timestamp=datetime.now(timezone.utc).isoformat(),mode=mode,prompt=version,
                prompt_hash=agent.fingerprint,model=agent.model,configuration=dict(
                    temperature=settings.llm_temperature,max_tokens=settings.llm_max_tokens,
                    max_attempts=agent.limit,timeout_seconds=settings.llm_timeout_seconds,
                    review_threshold=settings.llm_review_threshold,automatic_provider_fallback=False),
                summary=summarize(rows),rows=rows)


def main():
    parser=argparse.ArgumentParser(__doc__)
    parser.add_argument("--stage",choices=("baseline","final","live"),default="final")
    parser.add_argument("--max-live-requests",type=int,default=0)
    args=parser.parse_args()
    dev_path=ROOT/"datasets/qualification_cases.json"
    blind_path=ROOT/"datasets/holdout_cases.json"
    challenge_path=ROOT/"datasets/challenge_cases.json"
    dev=read(dev_path)
    settings=load_settings() if args.stage=="live" else Settings(llm_max_attempts=3)
    report=dict(dataset_version="phase4-1",dataset_sha256={
        path.stem:hashlib.sha256(path.read_bytes()).hexdigest() for path in (dev_path,blind_path,challenge_path) if path.exists()})
    if args.stage=="live":
        # Reserve the worst-case request budget for each paired lead up front.
        limit=settings.llm_max_attempts or settings.max_retry_attempts
        population=[r for r in read(blind_path) if not r["duplicate_of"]]
        n=min(len(population),args.max_live_requests//(2*limit))
        if not n or not settings.nvidia_api_key.get_secret_value().strip() or settings.llm_provider!="nvidia":
            parser.error("Select NVIDIA and configure credentials and a sufficient paired request budget")
        for version in ("v1","v2"):
            run=experiment(population[:n],version,"live",settings)
            report[version]=run
            if any(r["meta"] and any(e in ("authentication_failed","rate_limited","connection_failure","missing_credentials")
                   for e in r["meta"]["errors"]) for r in run["rows"]):
                break
        save(REPORTS/"live_comparison.json",report)
        return
    report["development"]=experiment(dev,"v2","offline",settings)
    if args.stage=="final":
        report["holdout"]=experiment(read(blind_path),"v2","offline",settings)
        report["challenge_retest"]=experiment(read(challenge_path),"v2","offline",settings)
        from evaluation.runners.failure_probes import run as failure_probes
        report["reliability"]=failure_probes()
        original=[r for r in dev if r["id"] in INPUTS]
        for version in ("v1","v2"):
            run=experiment(original,version,"replay",settings)
            if any(r["meta"] and r["meta"]["provider"]=="offline" for r in run["rows"]):
                raise ValueError("Unpaired replay fixture")
            report["replay_"+version]=run
    path=REPORTS/("before_corrections.json" if args.stage=="baseline" else "phase4_evaluation.json")
    if args.stage=="baseline" and path.exists():
        parser.error("Historical baseline exists")
    save(path,report)
    print(path)
    for key,run in report.items():
        if isinstance(run,dict) and "summary" in run:
            s=run["summary"]
            print(key,s["events"],s["ordinary"]["overall"]["accuracy"],s["safety"])


if __name__=="__main__":
    main()

