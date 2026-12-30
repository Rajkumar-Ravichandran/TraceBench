from scripts.demo import regressed_case_ids


def test_regressed_case_ids_returns_only_regressions_in_report_order():
    result = {
        "cases": [
            {"case_id": "first", "change": "regressed"},
            {"case_id": "steady", "change": "unchanged"},
            {"id": "second", "change": "regressed"},
        ]
    }

    assert regressed_case_ids(result) == ["first", "second"]


def test_regressed_case_ids_handles_no_cases():
    assert regressed_case_ids({"cases": []}) == []
