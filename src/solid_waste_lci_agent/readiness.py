from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _optional_json(path: Path) -> dict[str, Any]:
    return _json(path) if path.exists() else {"status": "missing"}


def _csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _readiness_status(blockers: list[dict[str, Any]]) -> str:
    return (
        "ready_for_writing_and_figures"
        if not blockers
        else "blocked_before_formal_validation"
    )


def build_prepublication_readiness(root: str | Path) -> dict[str, Any]:
    root = Path(root)
    tracks = _json(root / "results/study_tracks_v1/guardrail_audit.json")
    track_config = _json(
        root / "configs/two_track_study_guardrails_v1.json"
    )
    study_config = _json(
        root / "configs/literature_to_model_study_v1.json"
    )
    screening_config = _json(
        root / "configs/fulltext_screening_study_v1.json"
    )
    corpus = _json(root / "results/corpus_study_v1/corpus_audit.json")
    screening = _json(
        root
        / "data/corpus/discovery/cementitious_v1"
        / "screening_validation_outputs"
        / "screening_validation_audit.json"
    )
    human_reference = _csv_rows(
        root
        / "data/corpus/discovery/cementitious_v1"
        / "screening_human_reference_template.csv"
    )
    annotated_reference = sum(
        bool(row.get("reference_decision", "").strip())
        for row in human_reference
    )
    development = _json(
        root
        / "results/cementitious_development"
        / "development_run_audit.json"
    )
    prediction = _json(
        root
        / "results/cementitious_prediction_v1"
        / "prediction_study_audit.json"
    )
    ablation = _json(
        root / "results/generic_ablation_v1/ablation_results.json"
    )
    formal_generic_runs = _optional_json(
        root / "results/formal_generic_evaluation_v1/run_audit.json"
    )
    formal_generic_evaluation = _optional_json(
        root
        / "results/formal_generic_evaluation_v1"
        / "evaluation/evaluation_audit.json"
    )
    development_batch = _optional_json(
        root
        / "results/cementitious_development"
        / "development_batch_audit.json"
    )
    sample_planning = _optional_json(
        root / "results/sample_size_planning_v1/planning_audit.json"
    )
    generic_gold_packet = (
        root
        / "data/corpus/gold/generic_extraction_v1"
        / "blinded_reference_template.csv"
    )
    automatic_blockers = []
    if not (
        formal_generic_runs.get("status")
        == "model_runs_complete_pending_blinded_human_gold"
        and formal_generic_runs.get("papers") == 6
        and formal_generic_runs.get("formal_execution") is True
    ):
        automatic_blockers.append(
            {
                "code": "formal_generic_model_runs",
                "current": formal_generic_runs.get("status"),
                "required": (
                    "six frozen model runs with the versioned run config"
                ),
                "requires": "make run-formal-generic",
            }
        )
    if not (
        formal_generic_evaluation.get("missing_model_runs") == []
        and formal_generic_evaluation.get(
            "machine_prediction_fields", 0
        )
        > 0
    ):
        automatic_blockers.append(
            {
                "code": "formal_generic_scoring_pipeline",
                "current": formal_generic_evaluation.get("status"),
                "required": (
                    "machine fields exported and scorer waiting only on Gold"
                ),
                "requires": "make score-formal-generic",
            }
        )
    if not development_batch.get("automatic_batch_complete", False):
        automatic_blockers.append(
            {
                "code": "cementitious_development_batch",
                "current": development_batch.get("runs", 0),
                "required": development_batch.get("expected_runs", 51),
                "requires": (
                    "run all registered development papers with "
                    "direct_llm, schema_only_llm and full_agent"
                ),
            }
        )
    if sample_planning.get("status") not in {
        "prepared_pending_observed_data",
        "complete",
    }:
        automatic_blockers.append(
            {
                "code": "sample_size_planning_tools",
                "current": sample_planning.get("status"),
                "required": "prepared_pending_observed_data",
                "requires": "make plan-sample-sizes",
            }
        )
    if not generic_gold_packet.exists():
        automatic_blockers.append(
            {
                "code": "generic_gold_packet",
                "current": "missing",
                "required": "blank blinded packet",
                "requires": "make build-generic-gold",
            }
        )

    human_input_blockers = []
    sample_size = study_config.get("formal_sample_size", {})
    sample_status = sample_size.get("status")
    minimum_formal = sample_size.get(
        "minimum_publication_eligible_papers"
    )
    minimum_gold = sample_size.get("minimum_gold_papers")
    annotation_plan = study_config.get("human_annotation_plan", {})
    if sample_status != "frozen":
        human_input_blockers.append(
            {
                "code": "sample_size_justification",
                "current": sample_status,
                "required": "frozen",
                "requires": (
                    "protocol-based formal inclusion yield plus prediction "
                    "learning stability/power and Gold precision "
                    "justification"
                ),
            }
        )
    if (
        minimum_formal is not None
        and corpus.get("publication_eligible_papers", 0) < minimum_formal
    ):
        human_input_blockers.append(
            {
                "code": "formal_corpus_below_frozen_minimum",
                "current": corpus.get("publication_eligible_papers", 0),
                "required": minimum_formal,
                "requires": "protocol-based full-text inclusion",
            }
        )
    if (
        minimum_gold is not None
        and corpus.get("gold_candidates", 0) < minimum_gold
    ):
        human_input_blockers.append(
            {
                "code": "human_gold_below_frozen_minimum",
                "current": corpus.get("gold_candidates", 0),
                "required": minimum_gold,
                "requires": "human source-grounded extraction Gold",
            }
        )
    if ablation.get("status") != "complete":
        human_input_blockers.append(
            {
                "code": "generic_ablation_gold",
                "current": ablation.get("status"),
                "required": "complete",
                "requires": ablation.get("required_input"),
            }
        )
    if prediction.get("status") != "complete":
        human_input_blockers.append(
            {
                "code": "prediction_datasets",
                "current": prediction.get("status"),
                "required": "complete",
                "requires": "condition datasets plus frozen human-Gold test",
            }
        )
    formal_claims_supported = {
        key: value.get("currently_supported", False)
        for key, value in tracks.get("research_question_claims", {}).items()
    }
    publication_plan = track_config["publication_claim_plan"]
    required_rqs = publication_plan["required_research_questions"]
    optional_rqs = publication_plan["optional_research_questions"]
    for rq_id in required_rqs:
        if not formal_claims_supported.get(rq_id, False):
            human_input_blockers.append(
                {
                    "code": f"required_research_question:{rq_id}",
                    "current": False,
                    "required": True,
                    "requires": track_config["research_questions"][rq_id][
                        "claim_condition"
                    ],
                }
            )
    blockers = automatic_blockers + human_input_blockers
    status = (
        "automation_in_progress"
        if automatic_blockers
        else "ready_for_final_human_inputs"
        if human_input_blockers
        else "ready_for_writing_and_figures"
    )
    return {
        "status": status,
        "engineering": {
            "generic_agent_entrypoint": "implemented",
            "cementitious_adapter": "implemented",
            "extraction_methods": [
                "direct_llm",
                "schema_only_llm",
                "full_agent",
            ],
            "gold_runtime_isolation": "implemented_and_tested",
            "generic_ablation_framework": "implemented",
            "prediction_and_learning_curve_framework": "implemented",
        },
        "automation_preparation": {
            "status": (
                "complete"
                if not automatic_blockers
                else "in_progress"
            ),
            "formal_generic_model_runs": formal_generic_runs.get(
                "status"
            ),
            "formal_generic_machine_fields": (
                formal_generic_evaluation.get(
                    "machine_prediction_fields", 0
                )
            ),
            "generic_scoring_pipeline": (
                formal_generic_evaluation.get("status")
            ),
            "cementitious_development_runs": development_batch.get(
                "runs", 0
            ),
            "cementitious_expected_runs": development_batch.get(
                "expected_runs", 51
            ),
            "sample_size_planning": sample_planning.get("status"),
            "generic_gold_packet": (
                "prepared" if generic_gold_packet.exists() else "missing"
            ),
            "automatic_blockers": automatic_blockers,
        },
        "final_human_inputs": {
            "status": (
                "pending"
                if human_input_blockers
                else "complete"
            ),
            "generic_gold_status": formal_generic_evaluation.get(
                "status"
            ),
            "cementitious_gold_status": prediction.get("status"),
            "human_input_blockers": human_input_blockers,
        },
        "screening_validation": {
            "frozen_papers": screening.get("papers"),
            "role": screening_config.get("validation_role"),
            "status": screening_config.get("validation_status"),
            "human_reference_completed": annotated_reference,
            "metrics_status": screening_config.get(
                "validation_status"
            ),
            "blocks_primary_study": screening_config.get(
                "blocks_primary_study", False
            ),
            "preserved_for_optional_future_use": True,
            "machine_run_status": screening.get(
                "confusion_matrix_status"
            ),
        },
        "development_runs": {
            "runs": development.get("runs"),
            "status_counts": development.get("status_counts"),
            "model_ready_rows": development.get(
                "total_model_ready_rows"
            ),
            "formal_validation": False,
        },
        "formal_corpus": {
            "discovery_candidate_pool_target": study_config.get(
                "discovery_candidate_pool_target"
            ),
            "publication_eligible_papers": corpus.get(
                "publication_eligible_papers"
            ),
            "sample_size_status": sample_status,
            "minimum_publication_eligible_papers": minimum_formal,
            "gold_candidates": corpus.get("gold_candidates"),
            "minimum_gold_papers": minimum_gold,
            "human_annotation_design": annotation_plan.get(
                "current_design"
            ),
            "annotation_overlap_status": annotation_plan.get(
                "overlap_status"
            ),
        },
        "publication_claim_plan": {
            "required_research_questions": required_rqs,
            "optional_research_questions": optional_rqs,
            "optional_questions_block_writing": False,
        },
        "research_question_claims_supported": formal_claims_supported,
        "ready_for_writing_and_figures": False if blockers else True,
        "automatic_blockers": automatic_blockers,
        "human_input_blockers": human_input_blockers,
        "blockers": blockers,
    }
