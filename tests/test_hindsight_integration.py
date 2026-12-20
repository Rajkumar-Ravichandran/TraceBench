from __future__ import annotations

from pathlib import Path

from tracebench.evaluate import load_suite, score
from tracebench.otel import load_otlp

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def test_hindsight_bank_guard_passes_safe_trace_and_rejects_wrong_bank() -> None:
    suite = load_suite(EXAMPLES / "hindsight-recall-suite.json")
    baseline = score(suite, load_otlp(EXAMPLES / "hindsight-recall-baseline.otlp.json"))
    candidate = score(suite, load_otlp(EXAMPLES / "hindsight-recall-candidate.otlp.json"))

    assert baseline["summary"]["status"] == "pass"
    assert candidate["summary"]["status"] == "fail"
    failed = candidate["cases"][0]["assertions"][0]
    assert failed["id"] == "recall-uses-profile-bank"
    assert failed["status"] == "fail"


def test_span_attribute_requires_all_matching_spans_to_record_expected_value() -> None:
    suite = {
        "schema_version": 1,
        "id": "span-attribute-completeness",
        "cases": [{"id": "case", "assertions": [{
            "type": "span_attribute",
            "span": "hindsight.recall*",
            "key": "hindsight.bank_id",
            "equals": "profile-amber",
        }]}],
    }
    trace_path = EXAMPLES / "hindsight-recall-baseline.otlp.json"
    trace = load_otlp(trace_path)[0]
    operation = next(span for span in trace.spans if span.name == "hindsight.recall_retrieval")
    operation.attributes.pop("hindsight.bank_id")

    report = score(suite, [trace])

    assert report["cases"][0]["assertions"][0]["status"] == "not_evaluable"
