from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tracebench.cli import main
from tracebench.errors import InputError
from tracebench.otel import load_trace_file
from tracebench.pi_telemetry import FORMAT, load_pi_telemetry

EXAMPLE = Path(__file__).parents[1] / "examples" / "pi-telemetry-demo.json"


def _payload() -> dict:
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def _write(tmp_path: Path, payload: object, name: str = "pi-traces.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_loads_versioned_pi_trace_with_opaque_hashed_ids_and_timing() -> None:
    traces = load_trace_file(EXAMPLE)

    assert len(traces) == 1
    trace = traces[0]
    assert trace.source_format == "pi-telemetry-v1"
    assert trace.case_id == "pi-sdk-demo"
    assert re.fullmatch(r"[0-9a-f]{32}", trace.trace_id)
    assert len(trace.spans) == 2
    root, request = trace.spans
    assert root.parent_span_id is None
    assert request.parent_span_id == root.span_id
    assert request.start_ns == 1_767_200_000_020_000_000
    assert request.end_ns == 1_767_200_000_280_000_000
    assert request.events[0]["time_ns"] == 1_767_200_000_230_000_000
    assert request.status == "OK"


def test_schema_sensitive_span_and_event_attributes_are_report_redacted() -> None:
    trace = load_pi_telemetry(EXAMPLE)[0]
    request = next(span for span in trace.spans if span.name == "pi.ai.request")

    evidence = request.evidence()

    assert evidence["attributes"]["demo.customer_ref"] == "[REDACTED]"
    assert evidence["attributes"]["demo.output_items"] == 3
    assert evidence["events"][0]["attributes"]["demo.response_note"] == "[REDACTED]"
    assert request.attributes["demo.customer_ref"] == "synthetic-customer-42"
    assert request.evidence(("demo.output_*",))["attributes"]["demo.output_items"] == "[REDACTED]"


def test_cli_validates_import_and_existing_evaluator_can_score_it(tmp_path: Path, capsys) -> None:
    assert main(["validate", str(EXAMPLE)]) == 0
    assert '"format": "pi-telemetry-v1"' in capsys.readouterr().out

    suite = {
        "schema_version": 1,
        "id": "pi-local-demo",
        "cases": [
            {
                "id": "pi-sdk-demo",
                "assertions": [
                    {"id": "parent-links-valid", "type": "no_orphan_spans"}
                ],
            }
        ],
    }
    suite_path = _write(tmp_path, suite, "suite.json")
    report = tmp_path / "report.json"
    assert main(["score", "--suite", str(suite_path), "--traces", str(EXAMPLE), "--json-out", str(report)]) == 0
    assert json.loads(report.read_text(encoding="utf-8"))["summary"]["status"] == "pass"


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda value: value.update(format="tracebench.pi-telemetry/v2"), "format"),
        (lambda value: value["traces"][0]["spans"][1].update(status={"status": "unknown"}), "status"),
        (lambda value: value["traces"][0]["spans"][1].update(endedMs=1), "earlier"),
        (
            lambda value: value["traces"][0]["spans"][1].update(startedMs=10**400),
            "finite non-negative",
        ),
        (
            lambda value: value["traces"][0]["spans"][1].update(
                startedMs=(2**63 - 1) / 1_000_000
            ),
            "finite non-negative",
        ),
        (lambda value: value["traces"][0]["spans"][1]["events"][0].update(timeMs=999), "outside"),
        (lambda value: value["traces"][0]["spans"][1]["attributes"].update(bad={"nested": True}), "scalar"),
        (lambda value: value["schemas"][0]["spans"]["pi.ai.request"]["startAttributes"]["demo.customer_ref"].update(sensitive="yes"), "boolean"),
        (lambda value: value["traces"][0]["spans"][1].update(traceId="another-trace"), "does not match"),
        (lambda value: value["traces"][0]["spans"].append(value["traces"][0]["spans"][1].copy()), "duplicates span id"),
    ],
)
def test_rejects_malformed_trace_records(tmp_path: Path, mutate, message: str) -> None:
    payload = _payload()
    mutate(payload)

    with pytest.raises(InputError, match=message):
        load_pi_telemetry(_write(tmp_path, payload))


def test_rejects_duplicate_json_keys_and_symlinks(tmp_path: Path) -> None:
    duplicate = tmp_path / "duplicate.json"
    duplicate.write_text('{"format":"x","format":"y"}', encoding="utf-8")
    with pytest.raises(InputError, match="duplicate JSON key"):
        load_pi_telemetry(duplicate)

    target = _write(tmp_path, _payload(), "target.json")
    link = tmp_path / "link.json"
    link.symlink_to(target)
    with pytest.raises(InputError, match="symlink"):
        load_pi_telemetry(link)


def test_rejects_duplicate_trace_ids_and_bad_envelopes(tmp_path: Path) -> None:
    payload = _payload()
    payload["traces"].append(payload["traces"][0])
    with pytest.raises(InputError, match="duplicate traceId"):
        load_pi_telemetry(_write(tmp_path, payload))

    with pytest.raises(InputError, match=FORMAT):
        load_pi_telemetry(_write(tmp_path, {"format": "other", "traces": []}, "other.json"))
