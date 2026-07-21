from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_method_document_does_not_restore_arbitrary_sample_targets() -> None:
    text = (
        ROOT / "docs/evidence_based_study_design_v1.md"
    ).read_text(encoding="utf-8")
    forbidden = [
        "at least 300 eligible papers",
        "**Gold set:** 60 papers",
        "20% of the gold papers",
        "resolved by a senior domain reviewer",
        "a 300-paper, evidence-linked numerical corpus",
    ]
    for phrase in forbidden:
        assert phrase not in text


def test_config_does_not_assume_second_annotator_or_fixed_overlap() -> None:
    config = json.loads(
        (
            ROOT / "configs/literature_to_model_study_v1.json"
        ).read_text(encoding="utf-8")
    )
    assert "target_papers" not in config
    assert "gold_target_papers" not in config
    assert "annotation_overlap_fraction" not in config
    assert "annotation_overlap_seed" not in config
    plan = config["human_annotation_plan"]
    assert plan["current_design"] == (
        "single_expert_blinded_reference_and_gold"
    )
    assert plan["second_qualified_annotator_status"] == "not_confirmed"
    assert plan["overlap_fraction"] is None
    assert plan["overlap_seed"] is None
    assert not plan["agreement_claim_allowed"]
    assert not plan["adjudication_claim_allowed"]


def test_screening_comparison_is_optional_and_non_blocking() -> None:
    screening = json.loads(
        (
            ROOT / "configs/fulltext_screening_study_v1.json"
        ).read_text(encoding="utf-8")
    )
    study = json.loads(
        (
            ROOT / "configs/literature_to_model_study_v1.json"
        ).read_text(encoding="utf-8")
    )
    assert screening["validation_role"] == "optional_supplementary"
    assert screening["validation_status"] == (
        "deferred_optional_no_claim"
    )
    assert not screening["blocks_primary_study"]
    assert "required_future_validation" not in screening
    comparison = study["screening_classifier_comparison"]
    assert comparison["status"] == "deferred_optional_no_claim"
    assert not comparison["blocks_primary_study"]
    assert not comparison["may_support_rq1_rq2_or_rq3"]
