from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STUDY_PATH = ROOT / "configs/evidence_readiness_robustness_study_v3.json"
CONTRACT_PATH = ROOT / "configs/evidence_readiness_contract_v1.json"


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_v3_defines_the_agent_as_an_instrument_not_the_main_finding() -> None:
    study = load_json(STUDY_PATH)
    assert study["agent_is_not_the_primary_scientific_finding"] is True
    assert study["agent_role"] == (
        "scale_evidence_linked_claim_reconstruction_and_selective_rejection"
    )
    assert "cross_process_evidence_sufficiency_landscape" in study[
        "primary_outputs"
    ]
    assert "decision_robustness_and_ranking_flip_analysis" in study[
        "primary_outputs"
    ]


def test_v3_forbids_universal_process_and_prediction_claims() -> None:
    study = load_json(STUDY_PATH)
    forbidden = set(study["claims_not_allowed"])
    assert "agent_handles_any_solid_waste_paper" in forbidden
    assert "universal_process_ontology" in forbidden
    assert "fully_automated_lca" in forbidden
    assert "cross_process_prediction_from_one_shared_model" in forbidden


def test_common_contract_is_process_independent_and_non_scalarizing() -> None:
    contract = load_json(CONTRACT_PATH)
    required = {
        item["field_id"] for item in contract["required_common_fields"]
    }
    assert {
        "claim_text",
        "reported_outcome",
        "outcome_unit_or_type",
        "reference_basis",
        "reported_conditions",
        "source_evidence",
    }.issubset(required)
    assert contract["deterministic_rules"][
        "range_values_are_valid_structured_objects"
    ] is True
    assert contract["deterministic_rules"][
        "multiple_replicates_are_valid_structured_objects"
    ] is True
    assert contract["deterministic_rules"][
        "unsupported_scalarization_of_range_or_replicates"
    ] == "forbidden"


def test_manual_reference_is_sparse_and_deferred() -> None:
    study = load_json(STUDY_PATH)
    validation = study["study_stages"]["stage_4_agent_validation"]
    assert validation["reference_design"].startswith(
        "single_expert_blinded_reference"
    )
    assert validation["does_not_require"] == (
        "full_field_gold_for_each_process_family"
    )
    assert study["next_implementation_steps"][-1] == (
        "perform_single_expert_blinded_reference_last"
    )


def test_prior_negative_results_are_retained_without_becoming_positive() -> None:
    study = load_json(STUDY_PATH)
    prior = study["role_of_existing_results"]
    assert "negative" in prior["cementitious_prediction"]
    assert "frozen_negative_pilot" in prior[
        "thermochemical_external_challenge_v2"
    ]
    assert prior["may_be_used_as_primary_positive_validation"] is False


def test_v3_does_not_require_a_downstream_predictive_model() -> None:
    study = load_json(STUDY_PATH)
    assert study["downstream_predictive_model_required"] is False
    protocol_path = ROOT / study["validation_protocol_path"]
    protocol = load_json(protocol_path)
    assert protocol["publication_interpretation"][
        "downstream_model_required"
    ] is False
    assert len(protocol["required_validation_layers"]) == 4
