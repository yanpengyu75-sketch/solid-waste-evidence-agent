from __future__ import annotations

from scripts.build_paper_claim_gate import ROOT, build_claim_gate


def test_partial_reference_cannot_be_promoted_to_formal_claims() -> None:
    report = build_claim_gate(ROOT)
    claims = {item["claim_id"]: item for item in report["claims"]}
    progress = report["reference_progress"]
    assert claims["formal_accuracy_superiority"]["allowed"] is False
    assert claims["formal_error_acceptance"]["allowed"] is False
    assert claims["formal_risk_coverage"]["allowed"] is False
    if progress["completed"] < progress["expected"]:
        assert report["paper_status"] == "methods_and_diagnostic_results_only"


def test_twenty_row_evaluation_is_exploratory_not_confirmatory() -> None:
    report = build_claim_gate(ROOT)
    claims = {item["claim_id"]: item for item in report["claims"]}
    assert claims["formal_accuracy_superiority"]["allowed"] is False
    assert claims["frozen_exploratory_accuracy"]["required_qualifier"]
    assert claims["frozen_exploratory_error_acceptance"][
        "required_qualifier"
    ]
    assert claims["universal_solid_waste_generalization"]["allowed"] is False


def test_universal_generalization_is_never_claimed() -> None:
    report = build_claim_gate(ROOT)
    claims = {item["claim_id"]: item for item in report["claims"]}
    assert claims["universal_solid_waste_generalization"]["allowed"] is False
    assert claims["synthetic_decision_preservation_accuracy"][
        "allowed"
    ] is False


def test_partial_rates_require_diagnostic_qualifier() -> None:
    report = build_claim_gate(ROOT)
    claims = {item["claim_id"]: item for item in report["claims"]}
    partial = claims["partial_diagnostic_rates"]
    assert partial["allowed"] is True
    assert "Diagnostic only" in partial["required_qualifier"]
