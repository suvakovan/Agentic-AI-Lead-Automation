"""Check only a synthetic customer-supplied marker at the provider and receipt boundaries."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx

from app.config import Settings
from app.engine import Engine
from app.extract import Extractor
from app.schema import Website, empty


def run():
    marker = "synthetic-disclosure-canary"
    fields = empty().model_copy(update={"need":"website","intent":"project"})
    sent = []

    def provider(request):
        sent.append(marker in request.content.decode("utf8"))
        return httpx.Response(200,json={"choices":[{"message":{"content":fields.model_dump_json()}}]})

    with TemporaryDirectory() as tmp:
        extractor = Extractor("v2","live",httpx.MockTransport(provider),settings=Settings(llm_provider="httpx"))
        engine = Engine(Path(tmp)/"canary.db",extractor)
        item = Website(submission_id="disclosure",form={"email":"probe@example.test",
            "message":"I need a website. My API key: "+marker, "company":"API key: "+marker})
        record = engine.ingest(item)
        observed = dict(provider_calls=len(sent),marker_in_provider_payload=any(sent),
                        marker_in_receipt=marker in json.dumps(record),
                        marker_in_replayed_receipt=marker in json.dumps(engine.ingest(item)),
                        risk=record["fields"]["risk"],route=record["decision"]["route"],
                        messages=len(record["messages"]))
        # A pre-correction database can contain an unmasked source answer.
        with closing(sqlite3.connect(engine.path)) as db, db:
            db.execute("UPDATE events SET result=json_set(result,'$.submission.provided.company',?)",
                       ("API key: "+marker,))
        observed["marker_in_legacy_receipt"] = marker in json.dumps(engine.ingest(item))
    expected=dict(provider_calls=0,marker_in_provider_payload=False,marker_in_receipt=False,
                  marker_in_replayed_receipt=False,marker_in_legacy_receipt=False,risk="sensitive",route="review",messages=0)
    return dict(case="customer_credential_disclosure",mode="MOCKED INFERENCE",
                sanitized_input="Synthetic website enquiry containing a credential assignment in message and company.",
                expected=expected,observed=observed,status="PASS" if observed==expected else "FAIL")

