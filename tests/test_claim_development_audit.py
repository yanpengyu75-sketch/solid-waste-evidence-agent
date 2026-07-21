from __future__ import annotations

from scripts.audit_claim_readiness_development import (
    select_anchor_candidate,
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
        locator="Abstract",
        quote=quote,
        verified=True,
    )


def _component(value: str, quote: str) -> TextClaimComponent:
    return TextClaimComponent(
        value=value,
        status="reported",
        evidence=_evidence(quote),
    )


def _claim(
    claim_id: str,
    kind: str,
    values: list,
    quote: str,
) -> ClaimReadinessInput:
    return ClaimReadinessInput(
        claim_id=claim_id,
        comparative=False,
        claim_text=_component(quote, quote),
        material_or_waste_stream=_component("waste", quote),
        valorization_route=_component("route", quote),
        reported_outcome=ReportedOutcome(
            kind=kind,
            values=values,
            unit_or_type="%",
            basis=None,
            evidence=_evidence(quote),
        ),
        conditions_status="not_reported",
    )


def test_anchor_candidate_uses_frozen_numeric_outcome() -> None:
    reference = ReportedOutcome(
        kind="scalar",
        values=[28.98],
        unit_or_type="%",
        basis=None,
        evidence=_evidence("Highest bio-oil yield of 28.98%."),
    )
    candidate, diagnostics = select_anchor_candidate(
        [
            _claim("claim_01", "scalar", [20.0], "A yield of 20%."),
            _claim(
                "claim_02",
                "scalar",
                [28.98],
                "A maximum bio-oil yield of 28.98% was achieved.",
            ),
        ],
        ["highest bio-oil yield", "28.98%"],
        reference,
    )
    assert candidate is not None
    assert candidate.claim_id == "claim_02"
    assert diagnostics["values_match"] is True


def test_anchor_candidate_does_not_match_on_kind_alone() -> None:
    reference = ReportedOutcome(
        kind="range",
        values=[20.0, 77.0],
        unit_or_type="%",
        basis=None,
        evidence=_evidence("The difference was 20-77%."),
    )
    candidate, diagnostics = select_anchor_candidate(
        [
            _claim(
                "claim_01",
                "range",
                [25.0, 56.0],
                "The CO2 difference was 25-56%.",
            )
        ],
        ["20-77%", "more environmentally friendly"],
        reference,
    )
    assert candidate is None
    assert diagnostics["reason"] == (
        "no_exact_frozen_keyword_or_numeric_outcome_match"
    )


def test_anchor_candidate_matches_curve_points() -> None:
    reference = ReportedOutcome(
        kind="curve",
        values=[
            {"x": 240.0, "y": 29.9},
            {"x": 320.0, "y": 31.4},
            {"x": 400.0, "y": 26.0},
        ],
        unit_or_type="wt%",
        basis="oil yield by microwave power",
        evidence=_evidence("Oil yield changed with microwave power."),
    )
    candidate, diagnostics = select_anchor_candidate(
        [
            _claim(
                "claim_01",
                "curve",
                [
                    {"x": 400.0, "y": 26.0},
                    {"x": 240.0, "y": 29.9},
                    {"x": 320.0, "y": 31.4},
                ],
                "Oil yield changed with microwave power.",
            )
        ],
        [],
        reference,
    )
    assert candidate is not None
    assert diagnostics["values_match"] is True


def test_anchor_candidate_matches_optimum_parameters() -> None:
    reference = ReportedOutcome(
        kind="optimum",
        values=[
            {"name": "pH", "value": "5.0–6.0", "unit": None},
        ],
        unit_or_type="operating condition",
        basis="PCDD/F removal",
        evidence=_evidence("Removal was optimized at pH 5.0–6.0."),
    )
    candidate, diagnostics = select_anchor_candidate(
        [
            _claim(
                "claim_01",
                "optimum",
                [
                    {"name": "pH", "value": "5.0-6.0", "unit": None},
                ],
                "Removal was optimized at pH 5.0–6.0.",
            )
        ],
        [],
        reference,
    )
    assert candidate is not None
    assert diagnostics["values_match"] is True
