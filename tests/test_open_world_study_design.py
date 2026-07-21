from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "configs/open_world_model_construction_study_v2.json"
DOC_PATH = ROOT / "docs/open_world_model_construction_redesign_v2.md"


def load_config() -> dict:
    return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))


def test_open_world_design_does_not_require_domain_gold_for_every_process() -> None:
    config = load_config()
    assert config["primary_system_role"] == (
        "task_conditioned_literature_to_executable_model_agent"
    )
    assert not config["manual_verification"][
        "full_field_gold_for_every_process_family"
    ]
    assert all(
        not rq["requires_exhaustive_process_field_gold"]
        for rq in config["research_questions"].values()
    )


def test_cementitious_adapter_cannot_define_generic_scope() -> None:
    config = load_config()
    legacy = config["architecture"]["legacy_domain_adapters"]
    assert not legacy["may_define_generic_scope"]
    assert not legacy[
        "may_modify_reusable_core_from_domain_prediction_error"
    ]
    assert "cross_task_utility_from_cementitious_prediction_alone" in (
        config["claims_not_allowed"]
    )


def test_broad_transfer_requires_no_process_specific_code_change() -> None:
    config = load_config()
    protocol = config["transfer_protocol"]
    rq4 = config["research_questions"]["RQ4_unseen_task_transfer"]
    assert not protocol["evaluation_task_may_change_task_compiler"]
    assert not protocol["evaluation_task_may_add_process_specific_code"]
    assert protocol[
        "evaluation_task_may_supply_target_description_and_domain_terms"
    ]
    assert "without_core_or_process_specific_code_change" in rq4[
        "claim_condition"
    ]


def test_primary_endpoints_are_external_model_outputs_not_only_field_f1() -> None:
    config = load_config()
    rq1 = config["research_questions"]["RQ1_executable_reconstruction"]
    rq2 = config["research_questions"]["RQ2_heldout_data_utility"]
    endpoints = set(rq1["primary_endpoints"]) | set(
        rq2["primary_endpoints"]
    )
    assert "reported_numeric_outcome_reconstruction_error" in endpoints
    assert "executable_run_success_rate" in endpoints
    assert "paper_grouped_mae_or_task_appropriate_error" in endpoints
    assert "route_ranking_or_hotspot_agreement_when_applicable" in endpoints


def test_redesign_document_stops_fixed_schema_primary_claim() -> None:
    text = DOC_PATH.read_text(encoding="utf-8")
    normalized = " ".join(text.casefold().split())
    assert "supersedes as the primary paper plan" in normalized
    assert "no further mass expansion of the cementitious corpus" in (
        normalized
    )
    assert "exhaustive field-level gold would" in (
        normalized
    )
    assert "without changing the core or adding process-specific extraction code" in (
        normalized
    )
