from __future__ import annotations

from solid_waste_lci_agent.evidence_readiness import (
    ClaimReadinessInput,
    EvidenceAnchor,
    EvidenceLinkedCondition,
    ReportedOutcome,
    TextClaimComponent,
    assess_claim_readiness,
)


def evidence(verified: bool = True) -> EvidenceAnchor:
    return EvidenceAnchor(
        page=4,
        locator="Table 2",
        table_or_figure="Table 2",
        quote="The reported result is shown in Table 2.",
        verified=verified,
    )


def text_component(value: str) -> TextClaimComponent:
    return TextClaimComponent(
        value=value,
        status="reported",
        evidence=evidence(),
    )


def base_claim(
    outcome: ReportedOutcome,
    *,
    comparative: bool = False,
) -> ClaimReadinessInput:
    return ClaimReadinessInput(
        claim_id="claim_1",
        comparative=comparative,
        claim_text=text_component("The route achieved the reported yield."),
        material_or_waste_stream=text_component("waste feed"),
        valorization_route=text_component("thermal conversion"),
        reported_outcome=outcome,
        conditions_status="reported",
        reported_conditions=[
            EvidenceLinkedCondition(
                name="temperature",
                value=500,
                unit="degC",
                evidence=evidence(),
            )
        ],
        comparator=(
            text_component("reference route") if comparative else None
        ),
        reconstruction_reference="reported_table",
        required_reconstruction_inputs_complete=True,
        boundary_status="reported",
        uncertainty_status="reported",
        available_stressors=(
            ["electricity_background"] if comparative else []
        ),
    )


def test_range_outcome_is_reconstructible_without_scalarization() -> None:
    outcome = ReportedOutcome(
        kind="range",
        values=[15.0, 20.0],
        unit_or_type="mass%",
        basis="dry_feed_mass",
        evidence=evidence(),
    )
    result = assess_claim_readiness(base_claim(outcome))
    assert result.readiness_state == "reconstructible"
    assert result.accepted_for_reconstruction is True
    assert result.outcome_kind == "range"
    assert result.outcome_value_count == 2


def test_replicate_outcome_is_reconstructible_without_scalarization() -> None:
    outcome = ReportedOutcome(
        kind="replicates",
        values=[28.2, 27.8, 28.3],
        unit_or_type="%",
        basis="dry_feed_mass",
        evidence=evidence(),
    )
    result = assess_claim_readiness(base_claim(outcome))
    assert result.readiness_state == "reconstructible"
    assert result.outcome_kind == "replicates"
    assert result.outcome_value_count == 3


def test_missing_basis_lowers_readiness_instead_of_inventing_one() -> None:
    outcome = ReportedOutcome(
        kind="scalar",
        values=[28.98],
        unit_or_type="%",
        basis=None,
        evidence=evidence(),
    )
    result = assess_claim_readiness(base_claim(outcome))
    assert result.readiness_state == (
        "reported_but_not_reconstructible"
    )
    assert "reference_basis_missing" in result.blockers


def test_comparative_claim_with_stressor_is_decision_ready() -> None:
    outcome = ReportedOutcome(
        kind="ranking",
        values=["route_a", "route_b"],
        unit_or_type="ordered_routes",
        basis="one_tonne_waste_treated",
        evidence=evidence(),
    )
    result = assess_claim_readiness(
        base_claim(outcome, comparative=True)
    )
    assert result.readiness_state == "decision_stress_test_ready"
    assert result.accepted_for_decision_stress_test is True


def test_unverified_outcome_is_not_quantitatively_assessable() -> None:
    outcome = ReportedOutcome(
        kind="scalar",
        values=[0.5],
        unit_or_type="fraction",
        basis="dry_feed_mass",
        evidence=evidence(verified=False),
    )
    result = assess_claim_readiness(base_claim(outcome))
    assert result.readiness_state == "not_quantitatively_assessable"
    assert result.accepted_for_reconstruction is False
