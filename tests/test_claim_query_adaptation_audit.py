from __future__ import annotations

from scripts.audit_claim_readiness_query_adaptation import (
    _cross_metric_replicate_reason,
)
from solid_waste_lci_agent.evidence_readiness import (
    ClaimReadinessInput,
    EvidenceAnchor,
    ReportedOutcome,
    TextClaimComponent,
)


def _evidence(quote: str) -> EvidenceAnchor:
    return EvidenceAnchor(
        page=1,
        locator="Results",
        quote=quote,
        verified=True,
    )


def _claim(kind: str, quote: str) -> ClaimReadinessInput:
    evidence = _evidence(quote)
    component = TextClaimComponent(
        value=quote,
        status="reported",
        evidence=evidence,
    )
    return ClaimReadinessInput(
        claim_id="claim_01",
        comparative=False,
        claim_text=component,
        material_or_waste_stream=component,
        valorization_route=component,
        reported_outcome=ReportedOutcome(
            kind=kind,
            values=[97] if kind == "scalar" else [97, 94],
            unit_or_type="%",
            basis=None,
            evidence=evidence,
        ),
        conditions_status="not_reported",
    )


def test_cross_metric_replicates_are_detected() -> None:
    claim = _claim(
        "replicates",
        "The conversion was 97% with 94% selectivity.",
    )
    assert _cross_metric_replicate_reason(claim) == (
        "conversion_and_selectivity"
    )


def test_same_text_is_not_flagged_when_values_are_split_as_scalar() -> None:
    claim = _claim(
        "scalar",
        "The conversion was 97% with 94% selectivity.",
    )
    assert _cross_metric_replicate_reason(claim) is None
