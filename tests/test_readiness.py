from __future__ import annotations

from pathlib import Path

from solid_waste_lci_agent.readiness import (
    _readiness_status,
    build_prepublication_readiness,
)


ROOT = Path(__file__).resolve().parents[1]


def test_optional_research_question_does_not_block_readiness() -> None:
    assert _readiness_status([]) == "ready_for_writing_and_figures"


def test_repository_readiness_reports_real_human_blockers() -> None:
    report = build_prepublication_readiness(ROOT)
    assert report["status"] in {
        "automation_in_progress",
        "ready_for_final_human_inputs",
    }
    assert report["screening_validation"]["frozen_papers"] == 20
    assert report["screening_validation"]["human_reference_completed"] == 0
    assert report["screening_validation"]["role"] == (
        "optional_supplementary"
    )
    assert report["screening_validation"]["status"] == (
        "deferred_optional_no_claim"
    )
    assert not report["screening_validation"]["blocks_primary_study"]
    assert report["formal_corpus"]["publication_eligible_papers"] == 0
    assert report["formal_corpus"]["gold_candidates"] == 0
    assert report["formal_corpus"]["discovery_candidate_pool_target"] == 300
    assert report["formal_corpus"][
        "minimum_publication_eligible_papers"
    ] is None
    assert report["formal_corpus"]["minimum_gold_papers"] is None
    assert report["formal_corpus"]["human_annotation_design"] == (
        "single_expert_blinded_reference_and_gold"
    )
    assert report["formal_corpus"]["annotation_overlap_status"] == (
        "not_frozen_pending_precision_and_human_availability"
    )
    assert (
        "RQ4_cross_task_downstream_utility"
        in report["publication_claim_plan"][
            "optional_research_questions"
        ]
    )
    assert not report["ready_for_writing_and_figures"]
    assert report["blockers"] == (
        report["automatic_blockers"] + report["human_input_blockers"]
    )
    assert report["final_human_inputs"]["status"] == "pending"
    assert "screening_reference_completed" not in (
        report["final_human_inputs"]
    )
    assert {
        blocker["code"] for blocker in report["blockers"]
    } >= {
        "sample_size_justification",
        "generic_ablation_gold",
        "prediction_datasets",
        "required_research_question:RQ1_structured_extraction_transfer",
        "required_research_question:RQ2_component_contribution",
        "required_research_question:RQ3_cementitious_downstream_utility",
    }
    assert "screening_human_reference" not in {
        blocker["code"] for blocker in report["blockers"]
    }
    assert (
        "required_research_question:RQ4_cross_task_downstream_utility"
        not in {blocker["code"] for blocker in report["blockers"]}
    )
