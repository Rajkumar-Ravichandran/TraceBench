from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tracebench.context_mode_report import (
    evaluate_context_mode_report,
    render_context_mode_html,
)
from tracebench.errors import InputError

ROOT = Path(__file__).resolve().parents[1]


def _metric(samples: list[int | float]) -> dict:
    ordered = sorted(samples)
    middle = len(ordered) // 2
    median = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
    return {
        "n": len(samples), "median": median, "mean": sum(samples) / len(samples),
        "sigma": 0, "min": min(samples), "max": max(samples), "samples": samples,
    }


def _case(case_id: str, *, raw: list[int] | None = None, context: list[int] | None = None, digest: str = "a" * 64) -> dict:
    return {
        "id": case_id, "group": "private-group-marker", "title": "private title marker",
        "command": "private command marker", "ok": True, "synthetic": False,
        "inputs": [f"private-fixture-{digest[:4]}"], "fixture_sha": digest,
        "metrics": {
            "raw_bytes": _metric(raw or [1_000, 1_000, 1_000]),
            "ctx_bytes": _metric(context or [200, 220, 240]),
            "hook_ms": _metric([10, 11, 12]),
            "exec_ms": _metric([20, 21, 22]),
        },
    }


def _export(cases: list[dict], *, digest: str = "a" * 64, platform: str = "darwin") -> dict:
    fixtures = {}
    results = []
    for case in cases:
        fixture_name = case["inputs"][0]
        fixtures[fixture_name] = {"sha256": case.pop("fixture_sha", digest), "bytes": 1000}
        results.append(case)
    return {
        "schema": 1, "date": "2026-11-01", "runs": 3,
        "context_mode": {"version": "2.0.0-test", "commit": "abc123"},
        "env": {"os": "Darwin 23.5.0", "platform": platform, "arch": "arm64", "node": "v26.8.1", "cpu": "private cpu marker", "cores": 10, "ram_gb": 32},
        "fixtures": fixtures,
        "quality_misses": ["private quality marker"], "results": results,
    }


def _write(tmp_path: Path, data: dict, name: str) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_report_summarizes_only_selected_metrics_and_omits_source_text(tmp_path):
    path = _write(tmp_path, _export([_case("private-case-marker")]), "benchmark.json")
    report = evaluate_context_mode_report(path)
    assert report["summary"]["case_count"] == 1
    assert report["summary"]["byte_saving_by_group"][0]["byte_saving_weighted_by_raw_bytes"] == pytest.approx(0.78)
    assert report["summary"]["negative_saving_case_count"] == 0
    assert report["baseline"]["quality_miss_count"] == 1
    rendered = json.dumps(report) + render_context_mode_html(report)
    for marker in ("private-case-marker", "private-group-marker", "private title marker", "private command marker", "private cpu marker", "private quality marker", "private-fixture-"):
        assert marker not in rendered


def test_comparison_pairs_same_fixture_and_suppresses_cross_machine_latency(tmp_path):
    baseline = _write(tmp_path, _export([_case("same", raw=[1000] * 3, context=[400] * 3), _case("different", digest="b" * 64)]), "base.json")
    candidate = _write(tmp_path, _export([_case("same", raw=[1000] * 3, context=[300] * 3), _case("different", digest="c" * 64)], platform="linux"), "candidate.json")
    report = evaluate_context_mode_report(baseline, candidate)
    comparison = report["comparison"]
    assert comparison["matched_cases"] == 1
    assert comparison["incompatible_shared_case_count"] == 1
    assert comparison["context_bytes_change_by_group"][0]["context_bytes_delta_candidate_minus_baseline"] == -100
    assert comparison["timing_comparable_environment"] is False
    assert not any(row["metric"].endswith("_ms") for row in comparison["metric_deltas_by_group"])


def test_comparison_pairs_fixture_by_hash_when_file_name_changes(tmp_path):
    baseline_case = _case("same")
    candidate_case = _case("same")
    candidate_case["inputs"] = ["renamed-fixture"]
    baseline = _write(tmp_path, _export([baseline_case]), "base.json")
    candidate = _write(tmp_path, _export([candidate_case]), "candidate.json")
    comparison = evaluate_context_mode_report(baseline, candidate)["comparison"]
    assert comparison["matched_cases"] == 1


def test_accepts_non_byte_scenarios_and_reports_all_metric_groups(tmp_path):
    case = _case("continuity")
    case["metrics"] = {"resume_ms": _metric([7, 8, 9]), "recall_found": _metric([1, 1, 1])}
    path = _write(tmp_path, _export([case]), "benchmark.json")
    summary = evaluate_context_mode_report(path)["summary"]
    assert summary["byte_comparison_case_count"] == 0
    assert {row["metric"] for row in summary["metric_summary_by_group"]} == {"resume_ms", "recall_found"}


def test_reports_timing_delta_when_full_environment_matches(tmp_path):
    baseline_case = _case("same")
    candidate_case = _case("same")
    candidate_case["metrics"]["hook_ms"] = _metric([11, 12, 13])
    baseline = _write(tmp_path, _export([baseline_case]), "base.json")
    candidate = _write(tmp_path, _export([candidate_case]), "candidate.json")
    comparison = evaluate_context_mode_report(baseline, candidate)["comparison"]
    assert comparison["timing_comparable_environment"] is True
    row = next(row for row in comparison["metric_deltas_by_group"] if row["metric"] == "hook_ms")
    assert row["median_delta"] == 1


def test_bootstrap_intervals_are_deterministic_and_use_repeated_samples(tmp_path):
    baseline_case = _case("same", raw=[900, 1_000, 1_100], context=[400, 500, 600])
    candidate_case = _case("same", raw=[900, 1_000, 1_100], context=[200, 300, 400])
    candidate_case["metrics"]["hook_ms"] = _metric([13, 14, 15])
    baseline = _write(tmp_path, _export([baseline_case]), "base.json")
    candidate = _write(tmp_path, _export([candidate_case]), "candidate.json")

    first = evaluate_context_mode_report(baseline, candidate, bootstrap_draws=300, seed=17)
    second = evaluate_context_mode_report(baseline, candidate, bootstrap_draws=300, seed=17)
    bootstrap = first["comparison"]["bootstrap"]
    byte_interval = bootstrap["context_bytes_change_by_group"][0]
    context_interval = next(
        row for row in bootstrap["metric_deltas_by_group"] if row["metric"] == "ctx_bytes"
    )

    assert bootstrap == second["comparison"]["bootstrap"]
    assert bootstrap["draws"] == 300
    assert bootstrap["seed"] == 17
    assert byte_interval["absolute_delta_interval_95"][0] <= -200
    assert byte_interval["absolute_delta_interval_95"][1] >= -200
    assert context_interval["interval_95"][0] <= -200
    assert context_interval["interval_95"][1] >= -200
    rendered = render_context_mode_html(first)
    assert "Descriptive bootstrap intervals" in rendered
    assert "Seed: 17" in rendered
    assert "private-case-marker" not in json.dumps(first) + rendered
    assert "not a significance test" in rendered


def test_bootstrap_results_are_stable_across_python_hash_seeds(tmp_path):
    baseline_case = _case("same", raw=[900, 1_000, 1_100], context=[400, 500, 600])
    candidate_case = _case("same", raw=[900, 1_000, 1_100], context=[200, 300, 400])
    baseline = _write(tmp_path, _export([baseline_case]), "base.json")
    candidate = _write(tmp_path, _export([candidate_case]), "candidate.json")
    reports = []

    for hash_seed in ("1", "8675309"):
        output = tmp_path / f"report-{hash_seed}.json"
        env = os.environ.copy()
        env["PYTHONHASHSEED"] = hash_seed
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "tracebench",
                "context-mode-report",
                str(baseline),
                "--candidate",
                str(candidate),
                "--bootstrap",
                "300",
                "--seed",
                "17",
                "--json-out",
                str(output),
            ],
            cwd=ROOT,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
        reports.append(json.loads(output.read_text())["comparison"]["bootstrap"])

    assert reports[0] == reports[1]


def test_bootstrap_uses_case_variation_when_raw_run_samples_are_unavailable(tmp_path):
    first_case = _case("first", context=[400, 500, 600])
    second_case = _case("second", context=[800, 900, 1_000], digest="b" * 64)
    candidate_first = _case("first", context=[200, 300, 400])
    candidate_second = _case("second", context=[700, 800, 900], digest="b" * 64)
    for case in (first_case, second_case, candidate_first, candidate_second):
        for metric in case["metrics"].values():
            metric.pop("samples")
    baseline = _write(tmp_path, _export([first_case, second_case]), "base.json")
    candidate = _write(tmp_path, _export([candidate_first, candidate_second]), "candidate.json")

    report = evaluate_context_mode_report(baseline, candidate, bootstrap_draws=200)
    interval = report["comparison"]["bootstrap"]["metric_deltas_by_group"]
    context = next(row for row in interval if row["metric"] == "ctx_bytes")
    assert context["case_count"] == 2
    assert context["interval_95"][0] <= context["interval_95"][1]


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"bootstrap_draws": 99}, "at least 100"),
        ({"bootstrap_draws": True}, "non-negative integer"),
        ({"seed": True}, "seed must be an integer"),
    ],
)
def test_rejects_invalid_bootstrap_options(tmp_path, kwargs, message):
    baseline = _write(tmp_path, _export([_case("case")]), "base.json")
    candidate = _write(tmp_path, _export([_case("case")]), "candidate.json")
    with pytest.raises(InputError, match=message):
        evaluate_context_mode_report(baseline, candidate, **kwargs)


def test_bootstrap_requires_candidate_export(tmp_path):
    baseline = _write(tmp_path, _export([_case("case")]), "base.json")
    with pytest.raises(InputError, match="requires a baseline and candidate"):
        evaluate_context_mode_report(baseline, bootstrap_draws=100)


def test_bootstrap_rejects_workload_above_resampling_limit(tmp_path, monkeypatch):
    baseline = _write(tmp_path, _export([_case("same")]), "base.json")
    candidate = _write(tmp_path, _export([_case("same")]), "candidate.json")
    monkeypatch.setattr("tracebench.context_mode_report.MAX_BOOTSTRAP_RESAMPLE_OPERATIONS", 1)

    with pytest.raises(InputError, match="exceeds the resampling limit"):
        evaluate_context_mode_report(baseline, candidate, bootstrap_draws=100)


def test_savings_can_be_negative_and_failed_cases_are_not_in_byte_totals(tmp_path):
    expensive = _case("expensive", raw=[100] * 3, context=[150] * 3)
    failed = _case("failed")
    failed["ok"] = False
    path = _write(tmp_path, _export([expensive, failed]), "benchmark.json")
    summary = evaluate_context_mode_report(path)["summary"]
    assert summary["negative_saving_case_count"] == 1
    assert summary["successful_case_count"] == 1
    assert summary["failed_case_count"] == 1
    assert summary["byte_saving_by_group"][0]["byte_saving_weighted_by_raw_bytes"] == pytest.approx(-0.5)


@pytest.mark.parametrize("mutate, message", [
    (lambda d: d.update(schema=2), "schema must be 1"),
    (lambda d: d["results"][0]["metrics"]["raw_bytes"].update(n=0), "n must be a positive integer"),
    (lambda d: d["results"][0]["inputs"].append("missing"), "valid fixture SHA-256"),
    (lambda d: d["results"].append(d["results"][0]), "duplicate case IDs"),
])
def test_rejects_invalid_benchmark_data(tmp_path, mutate, message):
    data = _export([_case("case")])
    mutate(data)
    with pytest.raises(InputError, match=message):
        evaluate_context_mode_report(_write(tmp_path, data, "invalid.json"))


def test_rejects_duplicate_json_keys(tmp_path):
    path = tmp_path / "duplicate.json"
    path.write_text('{"schema":1,"schema":1}', encoding="utf-8")
    with pytest.raises(InputError, match="duplicate JSON key"):
        evaluate_context_mode_report(path)


def test_cli_writes_json_and_html_reports(tmp_path):
    source = _write(tmp_path, _export([_case("private-case-marker")]), "benchmark.json")
    candidate = _write(tmp_path, _export([_case("private-case-marker", context=[100, 110, 120])]), "candidate.json")
    json_out = tmp_path / "report.json"
    html_out = tmp_path / "report.html"
    result = subprocess.run(
        [sys.executable, "-m", "tracebench", "context-mode-report", str(source),
         "--candidate", str(candidate), "--bootstrap", "100", "--seed", "3",
         "--json-out", str(json_out), "--html-out", str(html_out)],
        cwd=ROOT, check=False, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(json_out.read_text())["summary"]["case_count"] == 1
    assert json.loads(result.stdout)["comparison"]["bootstrap_draws"] == 100
    assert "Context Mode benchmark report" in html_out.read_text()
    assert "Descriptive bootstrap intervals" in html_out.read_text()
