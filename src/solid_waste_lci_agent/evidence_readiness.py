from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


ReadinessState = Literal[
    "not_quantitatively_assessable",
    "reported_but_not_reconstructible",
    "reconstructible",
    "decision_stress_test_ready",
]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceAnchor(StrictModel):
    page: int | None = Field(default=None, ge=1)
    locator: str = ""
    table_or_figure: str | None = None
    quote: str = ""
    verified: bool = False
    verification_note: str | None = None


class TextClaimComponent(StrictModel):
    value: str | None
    status: Literal["reported", "not_reported", "needs_review"]
    evidence: EvidenceAnchor


class ReportedOutcome(StrictModel):
    kind: Literal[
        "scalar",
        "range",
        "replicates",
        "curve",
        "ranking",
        "optimum",
    ]
    values: list[Any]
    unit_or_type: str | None
    basis: str | None
    evidence: EvidenceAnchor

    @model_validator(mode="after")
    def validate_outcome_shape(self) -> "ReportedOutcome":
        if not self.values:
            raise ValueError("reported outcome values must not be empty")
        if self.kind == "scalar" and len(self.values) != 1:
            raise ValueError("scalar outcome requires exactly one value")
        if self.kind == "range" and len(self.values) != 2:
            raise ValueError("range outcome requires lower and upper values")
        if self.kind == "replicates" and len(self.values) < 2:
            raise ValueError("replicate outcome requires at least two values")
        return self


class EvidenceLinkedCondition(StrictModel):
    name: str
    value: Any
    unit: str | None = None
    basis: str | None = None
    evidence: EvidenceAnchor


class ClaimReadinessInput(StrictModel):
    claim_id: str
    comparative: bool
    claim_text: TextClaimComponent
    material_or_waste_stream: TextClaimComponent
    valorization_route: TextClaimComponent
    reported_outcome: ReportedOutcome | None
    conditions_status: Literal[
        "reported",
        "not_applicable",
        "not_reported",
        "needs_review",
    ]
    reported_conditions: list[EvidenceLinkedCondition] = Field(
        default_factory=list
    )
    comparator: TextClaimComponent | None = None
    reconstruction_reference: Literal[
        "none",
        "reported_equation",
        "reported_table",
        "publisher_dataset",
        "author_dataset",
        "author_code",
        "machine_readable_table_verified_against_pdf",
        "single_expert_verified_anchor",
    ] = "none"
    required_reconstruction_inputs_complete: bool | None = None
    boundary_status: Literal[
        "reported",
        "not_applicable",
        "not_reported",
        "needs_review",
    ] = "not_reported"
    uncertainty_status: Literal[
        "reported",
        "not_applicable",
        "not_reported",
        "needs_review",
    ] = "not_reported"
    available_stressors: list[str] = Field(default_factory=list)
    unresolved_conflicts: list[str] = Field(default_factory=list)


class ClaimReadinessResult(StrictModel):
    claim_id: str
    readiness_state: ReadinessState
    accepted_for_reconstruction: bool
    accepted_for_decision_stress_test: bool
    blockers: list[str]
    review_items: list[str]
    outcome_kind: str | None
    outcome_value_count: int
    audit_log: list[dict[str, Any]]


def _verified_component(component: TextClaimComponent | None) -> bool:
    return bool(
        component is not None
        and component.status == "reported"
        and component.value
        and component.evidence.verified
        and component.evidence.quote.strip()
    )


def _verified_outcome(outcome: ReportedOutcome | None) -> bool:
    return bool(
        outcome is not None
        and outcome.values
        and outcome.evidence.verified
        and outcome.evidence.quote.strip()
    )


def assess_claim_readiness(
    claim: ClaimReadinessInput,
) -> ClaimReadinessResult:
    blockers: list[str] = []
    review_items: list[str] = []
    audit_log: list[dict[str, Any]] = []

    claim_verified = _verified_component(claim.claim_text)
    outcome_verified = _verified_outcome(claim.reported_outcome)
    audit_log.append(
        {
            "event": "verify_quantitative_claim",
            "claim_text_verified": claim_verified,
            "reported_outcome_verified": outcome_verified,
        }
    )

    if not claim_verified:
        blockers.append("claim_text_not_evidence_verified")
    if not outcome_verified:
        blockers.append("reported_outcome_not_evidence_verified")
    if blockers:
        return ClaimReadinessResult(
            claim_id=claim.claim_id,
            readiness_state="not_quantitatively_assessable",
            accepted_for_reconstruction=False,
            accepted_for_decision_stress_test=False,
            blockers=blockers,
            review_items=review_items,
            outcome_kind=(
                claim.reported_outcome.kind
                if claim.reported_outcome
                else None
            ),
            outcome_value_count=(
                len(claim.reported_outcome.values)
                if claim.reported_outcome
                else 0
            ),
            audit_log=audit_log,
        )

    if not _verified_component(claim.material_or_waste_stream):
        blockers.append("material_or_waste_stream_not_verified")
    if not _verified_component(claim.valorization_route):
        blockers.append("valorization_route_not_verified")

    outcome = claim.reported_outcome
    assert outcome is not None
    if not outcome.unit_or_type:
        blockers.append("outcome_unit_or_type_missing")
    if not outcome.basis:
        blockers.append("reference_basis_missing")
    if claim.conditions_status == "reported":
        if not claim.reported_conditions:
            blockers.append("reported_conditions_empty")
        for condition in claim.reported_conditions:
            if not condition.evidence.verified:
                blockers.append(
                    f"condition_evidence_unverified:{condition.name}"
                )
    elif claim.conditions_status != "not_applicable":
        blockers.append(
            f"reported_conditions_{claim.conditions_status}"
        )
    if claim.reconstruction_reference == "none":
        blockers.append("reconstruction_reference_missing")
    if claim.required_reconstruction_inputs_complete is not True:
        blockers.append("required_reconstruction_inputs_incomplete")
    if claim.unresolved_conflicts:
        blockers.append("unresolved_source_conflicts")
        review_items.extend(claim.unresolved_conflicts)

    accepted_for_reconstruction = not blockers
    audit_log.append(
        {
            "event": "reconstruction_gate",
            "accepted": accepted_for_reconstruction,
            "blockers": list(blockers),
            "outcome_kind": outcome.kind,
            "outcome_value_count": len(outcome.values),
        }
    )
    if not accepted_for_reconstruction:
        return ClaimReadinessResult(
            claim_id=claim.claim_id,
            readiness_state="reported_but_not_reconstructible",
            accepted_for_reconstruction=False,
            accepted_for_decision_stress_test=False,
            blockers=blockers,
            review_items=review_items,
            outcome_kind=outcome.kind,
            outcome_value_count=len(outcome.values),
            audit_log=audit_log,
        )

    decision_blockers: list[str] = []
    if claim.comparative:
        if not _verified_component(claim.comparator):
            decision_blockers.append("comparator_not_verified")
        if claim.boundary_status not in {"reported", "not_applicable"}:
            decision_blockers.append(
                f"boundary_{claim.boundary_status}"
            )
        if not claim.available_stressors:
            decision_blockers.append("no_pre_registered_stressor")
    else:
        decision_blockers.append("claim_is_not_comparative")

    accepted_for_decision = not decision_blockers
    audit_log.append(
        {
            "event": "decision_stress_test_gate",
            "accepted": accepted_for_decision,
            "blockers": decision_blockers,
        }
    )
    return ClaimReadinessResult(
        claim_id=claim.claim_id,
        readiness_state=(
            "decision_stress_test_ready"
            if accepted_for_decision
            else "reconstructible"
        ),
        accepted_for_reconstruction=True,
        accepted_for_decision_stress_test=accepted_for_decision,
        blockers=decision_blockers,
        review_items=review_items,
        outcome_kind=outcome.kind,
        outcome_value_count=len(outcome.values),
        audit_log=audit_log,
    )
