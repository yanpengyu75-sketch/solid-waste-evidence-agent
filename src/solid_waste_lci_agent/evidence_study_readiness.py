from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _optional_json(path: Path) -> dict[str, Any]:
    return _json(path) if path.exists() else {"status": "missing"}


def _csv_count(path: Path) -> int | None:
    if not path.exists():
        return None
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return sum(1 for _ in csv.DictReader(stream))


def _readiness_counts(result_root: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    if not result_root.exists():
        return counts
    for path in result_root.glob("*/readiness_results.json"):
        payload = _json(path)
        rows = payload if isinstance(payload, list) else payload.get(
            "results", []
        )
        for row in rows:
            state = row.get("readiness_state", "unknown")
            counts[state] = counts.get(state, 0) + 1
    return counts


def build_evidence_study_readiness(root: str | Path) -> dict[str, Any]:
    root = Path(root)
    requirements = _json(
        root
        / "configs/evidence_readiness_prepublication_requirements_v1.json"
    )
    study = _json(
        root / "configs/evidence_readiness_robustness_study_v3.json"
    )
    external_v2 = _optional_json(
        root
        / "results/claim_readiness_external_challenge_v2"
        / "external_challenge_audit.json"
    )
    uniqueness = _optional_json(
        root
        / "results/claim_readiness_external_challenge_v2"
        / "question_anchor_uniqueness_diagnostic.json"
    )
    post_run_review = _optional_json(
        root
        / "results/claim_readiness_external_challenge_v2"
        / "post_run_design_review.json"
    )

    formal_manifest = (
        root
        / "data/corpus/evidence_readiness_v3/formal_manifest.csv"
    )
    candidate_manifest = (
        root
        / "data/corpus/discovery/evidence_readiness_v3"
        / "candidate_manifest.csv"
    )
    discovery_audit = _optional_json(
        root
        / "results/evidence_readiness_v3/discovery_audit.json"
    )
    retrieval_pilot = _optional_json(
        root
        / "results/evidence_readiness_v3"
        / "retrieval_pilot_parse_audit.json"
    )
    reconstruction_development = _optional_json(
        root
        / "results/evidence_readiness_v3"
        / "reconstruction_development/development_audit.json"
    )
    sample_size_sensitivity = _optional_json(
        root
        / "results/evidence_readiness_v3"
        / "sample_size_sensitivity.json"
    )
    formal_sample_size_path = (
        root
        / "results/evidence_readiness_v3/sample_size_justification.json"
    )
    formal_sample_size = _optional_json(formal_sample_size_path)
    formal_freeze = _optional_json(
        root
        / "results/evidence_readiness_v3/formal_freeze_audit.json"
    )
    formal_retrieval = _optional_json(
        root
        / "results/evidence_readiness_v3/formal_retrieval_audit.json"
    )
    formal_question_uniqueness = _optional_json(
        root
        / "results/evidence_readiness_v3"
        / "formal_question_uniqueness_precheck.json"
    )
    formal_agent_input_freeze = _optional_json(
        root
        / "results/evidence_readiness_v3"
        / "formal_agent_input_freeze_audit.json"
    )
    formal_reserve = (
        root
        / "data/corpus/evidence_readiness_v3"
        / "formal_retrieval_reserve.csv"
    )
    formal_execution_path = (
        root / "results/evidence_readiness_v3/formal_execution_audit.json"
    )
    formal_execution = _optional_json(formal_execution_path)
    formal_baselines = _optional_json(
        root
        / "results/evidence_readiness_v3"
        / "formal_baseline_execution_audit.json"
    )
    reference_packet = _optional_json(
        root
        / "results/evidence_readiness_v3"
        / "formal_single_expert_reference_packet_audit.json"
    )
    reference_progress = _optional_json(
        root
        / "results/evidence_readiness_v3"
        / "formal_reference_progress_audit.json"
    )
    reconstruction_results = (
        root
        / "results/evidence_readiness_v3/reconstruction_audit.json"
    )
    decision_results = (
        root
        / "results/evidence_readiness_v3/decision_robustness_audit.json"
    )
    baseline_results = (
        root / "results/evidence_readiness_v3/baseline_audit.json"
    )
    human_reference = (
        root
        / "results/evidence_readiness_v3"
        / "single_expert_reference_audit.json"
    )
    human_reference_evaluation = _optional_json(human_reference)

    common_contract_complete = all(
        path.exists()
        for path in [
            root / study["common_contract_path"],
            root / study["validation_protocol_path"],
            root / "src/solid_waste_lci_agent/evidence_readiness.py",
            root / "src/solid_waste_lci_agent/claim_validation.py",
            root / "scripts/run_claim_readiness_agent.py",
        ]
    )
    reconstruction_pipeline_implemented = all(
        path.exists()
        for path in [
            root
            / "src/solid_waste_lci_agent/reported_reconstruction.py",
            root / "scripts/reconstruct_reported_result.py",
        ]
    )
    decision_pipeline_implemented = all(
        path.exists()
        for path in [
            root / "src/solid_waste_lci_agent/decision_robustness.py",
            root / "scripts/run_decision_robustness.py",
        ]
    )
    selective_metric_pipeline_implemented = all(
        path.exists()
        for path in [
            root / "src/solid_waste_lci_agent/selective_validation.py",
            root / "scripts/evaluate_selective_validation.py",
        ]
    )
    v2_execution_valid = bool(
        external_v2.get(
            "frozen_query_conditioned_execution_valid",
            external_v2.get("frozen_execution_valid", False),
        )
    )
    v2_readiness_counts = _readiness_counts(
        root / "results/claim_readiness_external_challenge_v2"
    )
    ambiguity_found = any(
        item.get("status") == "question_anchor_ambiguity_detected_post_run"
        for item in post_run_review.get(
            "benchmark_item_design_review", []
        )
    )
    uniqueness_screen_implemented = bool(
        uniqueness.get("paper_count") == 6
        and uniqueness.get("formal_performance_claim_allowed") is False
    )

    automatic_blockers: list[dict[str, Any]] = []
    if not common_contract_complete:
        automatic_blockers.append(
            {
                "code": "common_contract_and_readiness_gate",
                "requires": "implement common claim schema and deterministic gate",
            }
        )
    # v2 proves that a prospective execution path exists, but its uniqueness
    # audit was retrospective. A new formal benchmark must use the check before
    # runtime.
    if not (
        v2_execution_valid
        and uniqueness_screen_implemented
        and ambiguity_found
    ):
        automatic_blockers.append(
            {
                "code": "prospective_question_anchor_benchmark_protocol",
                "requires": "complete frozen query benchmark and ambiguity audit",
            }
        )
    prospective_precheck_complete = bool(
        formal_question_uniqueness.get("run_timing")
        == "before_tested_agent_execution"
        and formal_question_uniqueness.get("paper_count") == 101
        and formal_question_uniqueness.get("eligible_packet_count") == 33
        and formal_question_uniqueness.get("formal_accuracy_claim_allowed")
        is False
        and formal_agent_input_freeze.get("freeze_valid") is True
        and formal_agent_input_freeze.get("agent_input_rows") == 33
    )
    if not prospective_precheck_complete:
        automatic_blockers.append(
            {
                "code": "question_anchor_uniqueness_precheck",
                "current": "missing_or_not_prospective",
                "requires": (
                    "run and freeze the uniqueness precheck before formal "
                    "Agent execution"
                ),
            }
        )
    if not formal_manifest.exists():
        automatic_blockers.append(
            {
                "code": "stratified_cross_process_corpus_manifest",
                "current": "missing",
                "requires": str(formal_manifest.relative_to(root)),
            }
        )
    if not reconstruction_pipeline_implemented:
        automatic_blockers.append(
            {
                "code": "reported_result_reconstruction_pipeline",
                "current": "missing",
                "requires": (
                    "generic hash-verified reconstruction engine for "
                    "scalar, range, replicates, curve, ranking and optimum"
                ),
            }
        )
    if not decision_pipeline_implemented:
        automatic_blockers.append(
            {
                "code": "decision_robustness_pipeline",
                "current": "missing",
                "requires": (
                    "hash-verified alternative model with pre-registered "
                    "stressor ranges and ranking-flip analysis"
                ),
            }
        )
    if not selective_metric_pipeline_implemented:
        automatic_blockers.append(
            {
                "code": "baseline_and_selective_metric_pipeline",
                "current": "missing",
                "requires": (
                    "paired baseline evaluator for unsafe acceptance, "
                    "precision, coverage, risk-coverage and penalized utility"
                ),
            }
        )

    final_blockers: list[dict[str, Any]] = []
    for code, path in [
        ("formal_sample_size_justification", formal_sample_size_path),
        ("formal_cross_process_execution", formal_execution_path),
        ("reported_result_reconstruction_results", reconstruction_results),
        (
            "decision_robustness_results_or_pre_registered_no_eligible_claim_result",
            decision_results,
        ),
        ("single_expert_blinded_reference_results", human_reference),
    ]:
        if not path.exists():
            final_blockers.append(
                {
                    "code": code,
                    "current": "missing",
                    "requires": str(path.relative_to(root)),
                }
            )

    human_blockers = [
        blocker
        for blocker in final_blockers
        if blocker["code"] == "single_expert_blinded_reference_results"
    ]
    nonhuman_final_blockers = [
        blocker
        for blocker in final_blockers
        if blocker not in human_blockers
    ]
    status = (
        "automation_in_progress"
        if automatic_blockers or nonhuman_final_blockers
        else "ready_for_final_human_reference"
        if human_blockers
        else "ready_for_writing_and_figures"
    )
    return {
        "readiness_id": "evidence_readiness_primary_study_v1",
        "status": status,
        "primary_study_id": study["study_id"],
        "primary_article_type": study["primary_article_type"],
        "legacy_prediction_is_required": False,
        "current_machine_evidence": {
            "common_contract_and_gate_implemented": common_contract_complete,
            "external_challenge_v2_execution_valid": v2_execution_valid,
            "external_challenge_v2_formal_performance_claim_allowed": (
                external_v2.get("formal_performance_claim_allowed", False)
            ),
            "external_challenge_v2_readiness_counts": v2_readiness_counts,
            "question_anchor_ambiguity_detected": ambiguity_found,
            "question_anchor_uniqueness_screen_implemented": (
                uniqueness_screen_implemented
            ),
            "question_anchor_uniqueness_run_timing": uniqueness.get(
                "run_timing"
            ),
            "reported_result_reconstruction_pipeline_implemented": (
                reconstruction_pipeline_implemented
            ),
            "decision_robustness_pipeline_implemented": (
                decision_pipeline_implemented
            ),
            "baseline_and_selective_metric_pipeline_implemented": (
                selective_metric_pipeline_implemented
            ),
            "formal_cross_process_manifest_rows": _csv_count(
                formal_manifest
            ),
            "formal_cross_process_reserve_rows": _csv_count(
                formal_reserve
            ),
            "formal_retrieval_freeze_valid": formal_freeze.get(
                "freeze_valid", False
            ),
            "formal_retrieval_started": formal_freeze.get(
                "retrieval_started", False
            )
            or int(formal_retrieval.get("total_attempted", 0)) > 0,
            "formal_retrieval_target_reached": formal_retrieval.get(
                "target_reached", False
            ),
            "formal_verified_and_parsed_fulltexts": formal_retrieval.get(
                "verified_and_parsed", 0
            ),
            "formal_retrieval_eligible_for_agent_execution": (
                formal_retrieval.get(
                    "eligible_for_agent_execution", False
                )
            ),
            "formal_question_uniqueness_precheck_prospective": (
                prospective_precheck_complete
            ),
            "formal_question_packet_count": formal_question_uniqueness.get(
                "paper_count", 0
            ),
            "formal_unique_numeric_candidate_count": (
                formal_question_uniqueness.get("eligible_packet_count", 0)
            ),
            "formal_agent_input_freeze_valid": formal_agent_input_freeze.get(
                "freeze_valid", False
            ),
            "formal_agent_input_rows": formal_agent_input_freeze.get(
                "agent_input_rows", 0
            ),
            "formal_agent_execution_valid": formal_execution.get(
                "frozen_query_conditioned_execution_valid", False
            ),
            "formal_agent_present_run_count": formal_execution.get(
                "present_run_count", 0
            ),
            "formal_agent_status_counts": formal_execution.get(
                "status_counts", {}
            ),
            "formal_agent_extracted_claim_count": formal_execution.get(
                "total_extracted_claim_count", 0
            ),
            "formal_agent_evidence_verified_claim_count": (
                formal_execution.get("evidence_verified_claim_count", 0)
            ),
            "formal_agent_readiness_counts": formal_execution.get(
                "readiness_counts", {}
            ),
            "formal_agent_accepted_reconstruction_count": (
                formal_execution.get("accepted_reconstruction_count", 0)
            ),
            "formal_agent_decision_ready_count": formal_execution.get(
                "decision_stress_test_ready_count", 0
            ),
            "formal_agent_human_reference_pending": formal_execution.get(
                "human_reference_pending", True
            ),
            "formal_baseline_execution_valid": formal_baselines.get(
                "frozen_baseline_execution_valid", False
            ),
            "formal_baseline_present_paper_count": formal_baselines.get(
                "present_paper_count", 0
            ),
            "formal_baseline_status_counts": formal_baselines.get(
                "status_counts_by_method", {}
            ),
            "formal_reference_packet_blinded": bool(
                reference_packet.get("machine_outputs_hidden") is True
                and reference_packet.get("provisional_anchors_hidden")
                is True
                and reference_packet.get("error_count") == 0
                and reference_progress.get("machine_outputs_hidden", True)
                and not reference_progress.get("errors")
            ),
            "formal_reference_packet_rows": reference_packet.get(
                "row_count", 0
            ),
            "formal_reference_completed_rows": reference_progress.get(
                "completed_reference_rows",
                reference_packet.get("completed_reference_count", 0),
            ),
            "formal_reference_target_rows": reference_progress.get(
                "expected_reference_rows", 0
            ),
            "formal_reference_reserve_rows": reference_progress.get(
                "reserve_reference_rows", 0
            ),
            "formal_reference_evaluation_design": reference_progress.get(
                "evaluation_design"
            ),
            "formal_reference_evaluation_status": (
                human_reference_evaluation.get("status")
            ),
            "cross_process_metadata_candidate_rows": _csv_count(
                candidate_manifest
            ),
            "cross_process_candidate_pool_balanced": bool(
                discovery_audit.get("target_reached") is True
                and discovery_audit.get("duplicate_doi_count") == 0
            ),
            "cross_process_candidates_known_in_repository_history": (
                discovery_audit.get(
                    "repository_history_counts", {}
                ).get("known_in_repository_history", 0)
            ),
            "retrieval_pilot_attempted": retrieval_pilot.get(
                "attempted", 0
            ),
            "retrieval_pilot_verified_and_parsed": retrieval_pilot.get(
                "parsed_verified_pdf", 0
            ),
            "retrieval_pilot_verified_fraction": retrieval_pilot.get(
                "verified_fraction"
            ),
            "development_verified_source_data_files": (
                reconstruction_development.get(
                    "verified_source_data_files", 0
                )
            ),
            "development_real_source_reconstructions_completed": (
                reconstruction_development.get(
                    "completed_reconstructions", 0
                )
            ),
            "development_reconstruction_is_formal": (
                reconstruction_development.get(
                    "eligible_for_formal_evaluation", False
                )
            ),
            "sample_size_sensitivity_status": (
                sample_size_sensitivity.get("status")
            ),
            "formal_sample_size_selected": (
                formal_sample_size.get(
                    "formal_sample_size_selected",
                    sample_size_sensitivity.get(
                        "formal_sample_size_selected"
                    ),
                )
            ),
            "formal_sample_size_status": formal_sample_size.get(
                "status"
            ),
        },
        "stage_status": {
            "stage_1_evidence_sufficiency_landscape": (
                "formal_agent_execution_and_exploratory_reference_complete"
                if human_reference_evaluation.get("status") == "complete"
                and reference_progress.get(
                    "formal_reference_freeze_valid"
                )
                is True
                else "formal_agent_execution_complete_pending_human_reference"
                if formal_execution.get(
                    "frozen_query_conditioned_execution_valid"
                )
                is True
                else "formal_fulltext_target_reached_pending_anchor_precheck_"
                "and_agent_execution"
                if formal_retrieval.get("target_reached") is True
                and formal_retrieval.get(
                    "eligible_for_agent_execution"
                )
                is True
                else "formal_retrieval_frame_frozen_pending_fulltext_execution"
                if formal_manifest.exists()
                and formal_sample_size_path.exists()
                and formal_freeze.get("freeze_valid") is True
                else "metadata_candidate_pool_complete_pending_fulltext_"
                "inclusion_and_sample_size_justification"
            ),
            "stage_2_reported_result_reconstruction": (
                "formal_null_result_recorded_no_reconstructible_claims"
                if reconstruction_results.exists()
                and formal_execution.get(
                    "accepted_reconstruction_count"
                )
                == 0
                else "pending_null_result_audit_no_reconstructible_claims"
                if formal_execution.get(
                    "frozen_query_conditioned_execution_valid"
                )
                is True
                and formal_execution.get(
                    "accepted_reconstruction_count"
                )
                == 0
                else "pending_formal_reconstruction"
            ),
            "stage_3_decision_robustness": (
                "formal_null_result_recorded_no_decision_ready_claims"
                if decision_results.exists()
                and formal_execution.get(
                    "decision_stress_test_ready_count"
                )
                == 0
                else "pending_null_result_audit_no_decision_ready_claims"
                if formal_execution.get(
                    "frozen_query_conditioned_execution_valid"
                )
                is True
                and formal_execution.get(
                    "decision_stress_test_ready_count"
                )
                == 0
                else "pending_formal_decision_robustness"
            ),
            "stage_4_agent_validation": (
                "frozen_exploratory_reference_evaluation_complete"
                if human_reference_evaluation.get("status") == "complete"
                and reference_progress.get(
                    "formal_reference_freeze_valid"
                )
                is True
                else "paired_baselines_complete_blinded_reference_packet_ready"
                if formal_execution.get(
                    "frozen_query_conditioned_execution_valid"
                )
                is True
                and formal_baselines.get(
                    "frozen_baseline_execution_valid"
                )
                is True
                and reference_packet.get("error_count") == 0
                else "sealed_execution_complete_human_reference_pending"
                if formal_execution.get(
                    "frozen_query_conditioned_execution_valid"
                )
                is True
                else "diagnostic_v2_complete_formal_validation_pending"
            ),
        },
        "automatic_blockers": automatic_blockers,
        "nonhuman_final_blockers": nonhuman_final_blockers,
        "human_blockers": human_blockers,
        "ready_for_writing_and_figures": not final_blockers,
        "not_primary_requirements": requirements[
            "not_required_for_primary_study"
        ],
        "claim_boundary": (
            "The prospective 101-paper question screen and sealed 33-paper "
            "Agent and paired-baseline executions establish a frozen "
            "cross-process workflow and machine-auditable fail-closed "
            "outputs. A fixed 20-paper post-checkpoint single-expert subset "
            "now supports exploratory descriptive accuracy, "
            "error-acceptance and selective-risk reporting. It does not "
            "support confirmatory superiority or universal solid-waste "
            "generalization."
        ),
    }
