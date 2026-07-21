from __future__ import annotations

import pytest

from scripts.finalize_formal_no_eligible_results import (
    build_no_eligible_reports,
)


def _execution() -> dict:
    return {
        "frozen_query_conditioned_execution_valid": True,
        "present_run_count": 33,
        "total_extracted_claim_count": 37,
        "readiness_counts": {
            "reported_but_not_reconstructible": 37,
        },
        "accepted_reconstruction_count": 0,
        "decision_stress_test_ready_count": 0,
    }


def test_builds_auditable_null_results_when_no_claim_is_eligible() -> None:
    reconstruction, decision = build_no_eligible_reports(
        _execution(),
        "abc",
    )
    assert reconstruction["status"] == "completed_no_eligible_claims"
    assert reconstruction["reconstruction_attempt_count"] == 0
    assert decision["status"] == "completed_no_eligible_claims"
    assert decision["decision_stress_test_attempt_count"] == 0


def test_refuses_null_result_when_an_eligible_claim_exists() -> None:
    execution = _execution()
    execution["accepted_reconstruction_count"] = 1
    with pytest.raises(RuntimeError, match="eligible claims exist"):
        build_no_eligible_reports(execution, "abc")
