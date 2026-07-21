from __future__ import annotations

import json
from pathlib import Path

from solid_waste_lci_agent.evidence_study_readiness import (
    build_evidence_study_readiness,
)


ROOT = Path(__file__).resolve().parents[1]


def test_redesigned_readiness_does_not_require_prediction_model() -> None:
    report = build_evidence_study_readiness(ROOT)
    assert report["legacy_prediction_is_required"] is False
    assert "cementitious_prediction_model" in report[
        "not_primary_requirements"
    ]
    blocker_codes = {
        blocker["code"]
        for blocker in (
            report["automatic_blockers"]
            + report["nonhuman_final_blockers"]
            + report["human_blockers"]
        )
    }
    assert "prediction_datasets" not in blocker_codes
    assert "generic_ablation_gold" not in blocker_codes


def test_current_v2_is_diagnostic_not_formal_validation() -> None:
    report = build_evidence_study_readiness(ROOT)
    evidence = report["current_machine_evidence"]
    assert evidence["external_challenge_v2_execution_valid"] is True
    assert (
        evidence[
            "external_challenge_v2_formal_performance_claim_allowed"
        ]
        is False
    )
    assert evidence["question_anchor_ambiguity_detected"] is True
    assert (
        evidence["question_anchor_uniqueness_screen_implemented"]
        is True
    )
    assert (
        evidence[
            "reported_result_reconstruction_pipeline_implemented"
        ]
        is True
    )
    assert evidence["decision_robustness_pipeline_implemented"] is True
    assert (
        evidence[
            "baseline_and_selective_metric_pipeline_implemented"
        ]
        is True
    )
    assert evidence["cross_process_metadata_candidate_rows"] == 300
    assert evidence["cross_process_candidate_pool_balanced"] is True
    assert (
        evidence[
            "cross_process_candidates_known_in_repository_history"
        ]
        == 14
    )
    assert evidence["retrieval_pilot_attempted"] == 18
    assert evidence["retrieval_pilot_verified_and_parsed"] == 11
    assert evidence["development_verified_source_data_files"] == 14
    assert (
        evidence["development_real_source_reconstructions_completed"]
        == 2
    )
    assert evidence["development_reconstruction_is_formal"] is False
    assert (
        evidence["sample_size_sensitivity_status"]
        == "planning_not_frozen"
    )
    assert evidence["formal_sample_size_selected"] == 101
    assert (
        evidence["formal_sample_size_status"]
        == "frozen_before_retrieval"
    )
    assert evidence["formal_cross_process_manifest_rows"] == 166
    assert evidence["formal_cross_process_reserve_rows"] == 94
    assert evidence["formal_retrieval_freeze_valid"] is True
    assert evidence["formal_retrieval_started"] is True
    assert evidence["formal_retrieval_target_reached"] is True
    assert evidence["formal_verified_and_parsed_fulltexts"] == 101
    assert (
        evidence["formal_retrieval_eligible_for_agent_execution"]
        is True
    )
    assert evidence[
        "formal_question_uniqueness_precheck_prospective"
    ] is True
    assert evidence["formal_question_packet_count"] == 101
    assert evidence["formal_unique_numeric_candidate_count"] == 33
    assert evidence["formal_agent_input_freeze_valid"] is True
    assert evidence["formal_agent_input_rows"] == 33
    assert evidence["formal_agent_execution_valid"] is True
    assert evidence["formal_agent_present_run_count"] == 33
    assert evidence["formal_agent_extracted_claim_count"] == 37
    assert evidence["formal_agent_evidence_verified_claim_count"] == 37
    assert evidence["formal_agent_accepted_reconstruction_count"] == 0
    assert evidence["formal_agent_decision_ready_count"] == 0
    assert evidence["formal_baseline_execution_valid"] is True
    assert evidence["formal_baseline_present_paper_count"] == 33
    assert evidence["formal_reference_packet_blinded"] is True
    assert evidence["formal_reference_packet_rows"] == 33
    progress = json.loads(
        (
            ROOT
            / "results/evidence_readiness_v3"
            / "formal_reference_progress_audit.json"
        ).read_text(encoding="utf-8")
    )
    assert evidence["formal_reference_completed_rows"] == progress[
        "completed_reference_rows"
    ]
    assert evidence["formal_reference_target_rows"] == 20
    assert evidence["formal_reference_reserve_rows"] == 13
    assert evidence["formal_reference_evaluation_status"] == "complete"
    assert report["stage_status"][
        "stage_1_evidence_sufficiency_landscape"
    ] == "formal_agent_execution_and_exploratory_reference_complete"
    assert report["status"] == "ready_for_writing_and_figures"


def test_completed_exploratory_reference_clears_final_blocker() -> None:
    report = build_evidence_study_readiness(ROOT)
    assert report["human_blockers"] == []
    assert report["nonhuman_final_blockers"] == []
    assert report["ready_for_writing_and_figures"] is True
    assert "formal_cross_process_execution" not in {
        blocker["code"]
        for blocker in report["nonhuman_final_blockers"]
    }
    assert "formal_sample_size_justification" not in {
        blocker["code"]
        for blocker in report["nonhuman_final_blockers"]
    }
