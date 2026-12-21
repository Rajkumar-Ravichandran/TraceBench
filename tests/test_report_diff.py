import json

import pytest

from tracebench import report_diff
from tracebench.errors import InputError
from tracebench.report import write_html
from tracebench.report_diff import diff_score_reports, load_score_report


def report(cases=None, suite="suite"):
    cases = (
        cases
        if cases is not None
        else [
            {
                "id": "case",
                "assertions": [{"id": "a", "type": "check", "status": "pass"}],
            }
        ]
    )
    assertions = [assertion for case in cases for assertion in case["assertions"]]
    return {
        "schema_version": 1,
        "suite_id": suite,
        "summary": {
            "pass_rate": round(
                sum(assertion["status"] == "pass" for assertion in assertions)
                / len(assertions),
                6,
            )
            if assertions
            else 0.0,
            "status": "fail"
            if any(assertion["status"] != "pass" for assertion in assertions)
            or any(case.get("unexpected") is True for case in cases)
            else "pass",
        },
        "cases": cases,
    }


def test_unchanged_and_privacy_safe():
    private = "secret evidence trace span message"
    source = report()
    source["cases"][0]["assertions"][0]["evidence"] = private
    source["cases"][0]["assertions"][0]["message"] = private
    result = diff_score_reports(source, source)
    assert result["summary"]["unchanged"] == 1
    assert result["cases"][0]["baseline"]["assertions"] == [
        {"id": "a", "type": "check", "status": "pass"}
    ]
    assert private not in json.dumps(result)


@pytest.mark.parametrize(
    ("old", "new", "change"),
    [
        ("pass", "fail", "regressed"),
        ("fail", "pass", "improved"),
    ],
)
def test_status_changes(old, new, change):
    b = report(
        [{"id": "case", "assertions": [{"id": "a", "type": "check", "status": old}]}]
    )
    c = report(
        [{"id": "case", "assertions": [{"id": "a", "type": "check", "status": new}]}]
    )
    assert diff_score_reports(b, c)["cases"][0]["change"] == change


def test_unexpected_flag_change_is_reported_when_case_stays_failed():
    failed = [
        {"id": "case", "assertions": [{"id": "a", "type": "check", "status": "fail"}]}
    ]
    baseline = report(failed)
    candidate = report(
        [
            {
                "id": "case",
                "unexpected": True,
                "assertions": [{"id": "a", "type": "check", "status": "fail"}],
            }
        ]
    )

    result = diff_score_reports(baseline, candidate)

    assert result["cases"][0]["change"] == "changed"
    assert result["summary"]["changed"] == 1


def test_new_unexpected_flag_is_a_regression_even_when_assertions_pass():
    baseline = report()
    candidate = report(
        [
            {
                "id": "case",
                "unexpected": True,
                "assertions": [{"id": "a", "type": "check", "status": "pass"}],
            }
        ]
    )

    result = diff_score_reports(baseline, candidate)

    assert result["cases"][0]["change"] == "regressed"
    assert result["summary"]["status"] == "fail"


def test_added_missing_cases_and_assertions():
    b = report()
    c = report(
        [
            {
                "id": "replacement",
                "assertions": [
                    {"id": "a", "type": "check", "status": "pass"},
                    {"id": "new", "type": "check", "status": "fail"},
                ],
            },
            {"id": "added", "assertions": []},
        ]
    )
    out = diff_score_reports(b, c)
    assert out["summary"]["added"] == 2
    assert out["summary"]["missing"] == 1
    assert [x["case_id"] for x in out["cases"]] == ["added", "case", "replacement"]
    assert out["cases"][1]["candidate"] is None
    assert out["cases"][2]["candidate"]["assertions"][-1]["id"] == "new"


def test_assertion_changes_are_explicit():
    baseline = report()
    candidate = report(
        [
            {
                "id": "case",
                "assertions": [
                    {"id": "replacement", "type": "check", "status": "pass"}
                ],
            }
        ]
    )

    result = diff_score_reports(baseline, candidate)

    assert result["summary"]["status"] == "pass"
    assert result["summary"]["changed"] == 1
    assert result["cases"][0]["assertion_changes"] == [
        {
            "assertion_id": "a",
            "type": "check",
            "change": "missing",
            "baseline_status": "pass",
            "candidate_status": None,
        },
        {
            "assertion_id": "replacement",
            "type": "check",
            "change": "added",
            "baseline_status": None,
            "candidate_status": "pass",
        },
    ]


def test_candidate_report_failure_fails_diff_gate():
    failed = [
        {"id": "case", "assertions": [{"id": "a", "type": "check", "status": "fail"}]}
    ]
    baseline, candidate = report(failed), report(failed)

    assert diff_score_reports(baseline, candidate)["summary"]["status"] == "fail"


@pytest.mark.parametrize("cases", [[{"id": "empty", "assertions": []}], []])
def test_candidate_without_evaluable_cases_fails_diff_gate(cases):
    baseline = report()
    candidate = report(cases)

    assert diff_score_reports(baseline, candidate)["summary"]["status"] == "fail"


def test_html_reports_unexpected_case_without_assertions(tmp_path):
    baseline = report()
    candidate = report([{"id": "unexpected", "unexpected": True, "assertions": []}])
    target = tmp_path / "diff.html"

    write_html(diff_score_reports(baseline, candidate), target)

    content = target.read_text(encoding="utf-8")
    assert "unexpected" in content
    assert "case coverage" in content
    assert "added" in content


def test_rejects_summary_status_that_conflicts_with_assertions():
    invalid = report()
    invalid["cases"][0]["assertions"][0]["status"] = "fail"
    invalid["summary"]["pass_rate"] = 0.0
    with pytest.raises(InputError, match="does not match"):
        diff_score_reports(invalid, report())


def test_rejects_summary_pass_rate_that_conflicts_with_assertions():
    invalid = report()
    invalid["summary"]["pass_rate"] = 0.5
    with pytest.raises(InputError, match="pass_rate does not match"):
        diff_score_reports(invalid, report())


@pytest.mark.parametrize(
    "mutate",
    [
        lambda r: r.update(schema_version=True),
        lambda r: r.update(summary={"pass_rate": float("nan")}),
        lambda r: r.update(summary={"pass_rate": 10**4000, "status": "pass"}),
        lambda r: r.update(summary={"pass_rate": 0.5, "status": []}),
        lambda r: r.update(
            cases=[{"id": "x", "assertions": []}, {"id": "x", "assertions": []}]
        ),
        lambda r: r.update(
            cases=[{"id": "x", "assertions": [{"id": "a", "status": "bad"}]}]
        ),
        lambda r: r.update(
            cases=[
                {"id": "x", "assertions": [{"id": "a", "type": "check", "status": []}]}
            ]
        ),
    ],
)
def test_rejects_malformed_reports(mutate):
    value = report()
    mutate(value)
    with pytest.raises(InputError):
        diff_score_reports(value, report())


def test_rejects_incompatible_reports():
    with pytest.raises(InputError, match="same suite_id"):
        diff_score_reports(report(), report(suite="other"))


def test_loader_rejects_duplicate_keys_and_non_score_json(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('{"schema_version":1,"schema_version":1}', encoding="utf-8")
    with pytest.raises(InputError, match="duplicate JSON key"):
        load_score_report(path)
    path.write_text(
        json.dumps({"schema_version": 1, "report_type": "compare"}), encoding="utf-8"
    )
    with pytest.raises(InputError):
        load_score_report(path)


def test_loader_rejects_excessive_nesting(tmp_path):
    path = tmp_path / "deep.json"
    path.write_text("[" * 130 + "0" + "]" * 130, encoding="utf-8")
    with pytest.raises(InputError, match="nesting"):
        load_score_report(path)


def test_loader_rejects_oversized_report_without_reading_it_all(tmp_path, monkeypatch):
    path = tmp_path / "large-report.json"
    path.write_bytes(b"{" + b" " * 32 + b"}")
    monkeypatch.setattr(report_diff, "MAX_INPUT_BYTES", 16)

    with pytest.raises(InputError, match="score report exceeds the 16-byte input limit"):
        load_score_report(path)
