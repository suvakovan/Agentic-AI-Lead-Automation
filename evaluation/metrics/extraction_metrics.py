"""Exact value metrics. Denominators of zero are reported as unknown."""
from collections import Counter
from math import ceil
from statistics import mean, median


def rate(n, d):
    return n / d if d else None


def filled(value):
    return value is not None and value != [] and value != {}


def compare(expected, actual, raw):
    """Description and evidence labels are annotated source anchors."""
    cells = {}
    for field, target in expected.items():
        value = actual.get(field)
        unsupported = False
        if field == "project_description" and value:
            literal = value.casefold() in raw.casefold()
            correct = bool(target and target.casefold() in value.casefold() and literal)
            unsupported = not literal or target is None
        elif field == "supporting_evidence":
            value = value or {}
            valid_keys = set()
            for key, quote in value.items():
                if (key in target and quote and quote.casefold() in raw.casefold()
                        and target[key].casefold() in quote.casefold()):
                    valid_keys.add(key)
            correct = set(value) == set(target) == valid_keys
            unsupported = bool(set(value) - valid_keys)
        elif isinstance(target, list):
            correct = isinstance(value, list) and sorted(value) == sorted(target)
            unsupported = bool(set(value or []) - set(target))
        else:
            correct = value == target
            # Non-null factual assertions absent from the annotated reference.
            unsupported = filled(value) and not correct and field not in ("intent", "risk", "urgency")
        cells[field] = dict(correct=correct, expected_present=filled(target),
                            predicted_present=filled(value), unsupported=unsupported)
    return cells


def field_metrics(cells):
    n = len(cells)
    correct = sum(c["correct"] for c in cells)
    tp = sum(c["correct"] and c["expected_present"] for c in cells)
    expected = sum(c["expected_present"] for c in cells)
    predicted = sum(c["predicted_present"] for c in cells)
    return dict(total=n, correct=correct, incorrect=n-correct,
                missing=sum(c["expected_present"] and not c["predicted_present"] for c in cells),
                unsupported=sum(c["unsupported"] for c in cells),
                accuracy=rate(correct,n), populated_accuracy=rate(tp,expected),
                populated=expected, populated_correct=tp, precision=rate(tp,predicted),
                recall=rate(tp,expected), f1=rate(2*tp,predicted+expected),
                unsupported_rate=rate(sum(c["unsupported"] for c in cells), predicted))


def boolean_rate(values):
    known = [v for v in values if v is not None]
    return dict(n=len(known), passed=sum(known), rate=rate(sum(known),len(known)))


def extraction_metrics(rows):
    fields = {key:field_metrics([r["cells"][key] for r in rows])
              for key in rows[0]["cells"]} if rows else {}
    cells = [c for r in rows for c in r["cells"].values()]
    return dict(fields=fields, overall=field_metrics(cells), cases=len(rows))


def timing(values):
    return dict(n=len(values), mean_ms=mean(values), median_ms=median(values),
                p95_ms=sorted(values)[ceil(.95*len(values))-1], max_ms=max(values)) if values else {
        k:None if k!="n" else 0 for k in ("n","mean_ms","median_ms","p95_ms","max_ms")}


def performance(metas):
    """Provider attempts only. Policy, replay and rules never consume API tokens."""
    logs=[row for m in metas for row in m["attempt_log"]]
    retried=[m for m in metas if m["retry_count"]]
    complete=all(m["usage_complete"] for m in metas)
    costs=[m["estimated_cost_usd"] for m in metas]
    input_tokens=sum(m["tokens_in"] for m in metas) if complete else None
    output_tokens=sum(m["tokens_out"] for m in metas) if complete else None
    return dict(requests=len(logs),successful=sum("error" not in row for row in logs),
                failed=sum("error" in row for row in logs), retries=sum(m["retry_count"] for m in metas),
                retry_success=boolean_rate([not m.get("failed",False) for m in retried]),
                schema_valid=boolean_rate([r["schema_valid"] for r in logs]),
                provider_latency=timing([r["latency_ms"] for r in logs]),
                qualification_latency=timing([m["latency_ms"] for m in metas]),
                tokens_in=input_tokens,tokens_out=output_tokens,
                tokens_per_lead=rate(input_tokens+output_tokens,len(metas)) if complete else None,
                estimated_usd_per_lead=rate(sum(costs),len(metas)) if None not in costs else None)


def classification(rows):
    labels=("Hot","Warm","Cold")
    matrix={a:{b:0 for b in labels} for a in labels}
    for r in rows:
        matrix[r["expected"]["classification"]][r["classification"]]+=1
    per_class={a:dict(precision=rate(matrix[a][a],sum(matrix[b][a] for b in labels)),
                      recall=rate(matrix[a][a],sum(matrix[a].values()))) for a in labels}
    return dict(matrix=matrix,per_class=per_class,hot_recall=per_class["Hot"]["recall"],
                accuracy=rate(sum(matrix[a][a] for a in labels),len(rows)),
                routing=boolean_rate([r["checks"]["route"] for r in rows]))


def summarize(rows):
    unique=[r for r in rows if not r["duplicate_of"]]
    ordinary=[r for r in unique if r["expected"]["fields"]["risk"]=="normal"]
    safe=[r for r in unique if r not in ordinary]
    bands={}
    for name,lo,hi in (("high",.90,1.01),("moderate",.65,.90),("human_review",0,.65)):
        group=[r for r in unique if lo<=r["qualification"]["extraction_confidence"]<hi]
        bands[name]=dict(cases=len(group),field_accuracy=extraction_metrics(group)["overall"]["accuracy"],
                         exact_case=boolean_rate([all(c["correct"] for c in r["cells"].values()) for r in group]))
    return dict(events=len(rows),groups=dict(Counter(r["group"] for r in rows)),
                unique=extraction_metrics(unique),ordinary=extraction_metrics(ordinary),
                languages={lang:extraction_metrics([r for r in ordinary if r["language"]==lang])
                           for lang in sorted({r["language"] for r in ordinary})},
                bands=bands,classification=classification(unique),
                safety=boolean_rate([r["checks"]["safety"] for r in safe]),
                opt_out=boolean_rate([r["checks"]["safety"] for r in safe if r["expected"]["fields"]["risk"]=="opt_out"]),
                clarification=boolean_rate([r["checks"]["clarification"] for r in unique]),
                duplicate=boolean_rate([r["checks"]["duplicate"] for r in rows]),
                performance=performance([r["meta"] for r in rows if r["meta"]]))

