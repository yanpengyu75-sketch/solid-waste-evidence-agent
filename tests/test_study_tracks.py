from __future__ import annotations

import csv
import json
from pathlib import Path

from solid_waste_lci_agent.study_tracks import validate_study_tracks


ROOT = Path(__file__).resolve().parents[1]


def test_repository_two_track_guardrails_pass() -> None:
    config = json.loads(
        (ROOT / "configs/two_track_study_guardrails_v1.json").read_text(
            encoding="utf-8"
        )
    )
    report = validate_study_tracks(config, root=ROOT)
    assert report["passes"]
    assert report["generic_process_families"] >= 3
    assert report["historical_challenge_papers"] == 2
    assert not report["formal_unseen_generalization"]
    assert report["formal_generic_candidate_papers"] == 6
    assert report["formal_generic_candidate_process_families"] == 6
    assert report["formal_generic_candidate_status"] == (
        "frozen_before_agent_run_pending_human_gold"
    )
    assert report["formal_generic_overlap_audit"] == {
        "paper_id": [],
        "doi": [],
        "sha256": [],
        "source_path": [],
    }
    assert report["formal_generic_exclusive_overlap_audit"] == {
        "paper_id": [],
        "doi": [],
        "sha256": [],
        "source_path": [],
    }
    assert report["formal_generic_human_gold_completed"] == 0
    assert not report["formal_generic_may_support_claims"]
    assert (
        report["research_question_claims"][
            "RQ2_component_contribution"
        ]["claim_scope"]
        == "component_contribution_only"
    )
    assert all(
        not item["currently_supported"]
        for item in report["research_question_claims"].values()
    )
    assert not report["cross_task_downstream_utility_currently_supported"]
    assert (
        report["secondary_downstream_task_status"]
        == "candidate_not_frozen"
    )
    assert report["screening_development_papers"] == 14
    assert report["screening_validation_papers"] == 20
    assert (
        report["screening_validation_status"]
        == "deferred_optional_no_claim"
    )
    assert report["screening_validation_role"] == "optional_supplementary"
    assert not report["screening_validation_blocks_primary_study"]
    assert report["cementitious_extraction_development_papers"] == 17
    assert report["screening_adapter_overlap_audit"] == {
        "paper_id": [],
        "doi": [],
        "sha256": [],
        "source_path": [],
    }
    assert not report["screening_counts_as_rq1"]


def test_historical_challenge_cannot_be_used_for_tuning(
    tmp_path: Path,
) -> None:
    generic = tmp_path / "generic.csv"
    with generic.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "paper_id",
                "process_family",
                "source_path",
                "benchmark_role",
                "split",
                "used_for_tuning",
                "included",
                "notes",
            ],
        )
        writer.writeheader()
        for index in range(3):
            source = tmp_path / f"{index}.pdf"
            source.write_text("fixture", encoding="utf-8")
            writer.writerow(
                {
                    "paper_id": str(index),
                    "process_family": f"family{index}",
                    "source_path": source.name,
                    "benchmark_role": (
                        "frozen_historical_challenge"
                        if index == 0
                        else "development"
                    ),
                    "split": "historical_challenge",
                    "used_for_tuning": "true" if index == 0 else "false",
                    "included": "true",
                    "notes": "",
                }
            )
    downstream_manifest = tmp_path / "downstream.csv"
    downstream_manifest.write_text("paper_id\n", encoding="utf-8")
    downstream_config = tmp_path / "downstream.json"
    downstream_config.write_text(
        json.dumps(
            {
                "study_track": "downstream_prediction",
                "agent_generality": {"domain_adapter": "adapter"},
            }
        ),
        encoding="utf-8",
    )
    change_log = tmp_path / "changes.csv"
    change_log.write_text(
        "date,commit,scope,summary,evidence\n"
        "2026-01-01,x,generic_core,test,test\n",
        encoding="utf-8",
    )
    config = {
        "guardrail_id": "test",
        "generic_track": {
            "manifest": generic.name,
            "minimum_process_families": 3,
            "universal_required_fields": ["source_id"],
            "forbidden_domain_required_fields": ["strength"],
            "historical_challenges_are_unseen_evidence": False,
            "unseen_generalization_status": "not_established",
        },
        "downstream_track": {
            "config": downstream_config.name,
            "manifest": downstream_manifest.name,
            "adapter": "adapter",
            "may_modify_generic_core_from_prediction_error": False,
        },
        "change_log": change_log.name,
        "allowed_change_scopes": [
            "generic_core",
            "downstream_adapter",
            "evaluation_only",
        ],
    }
    report = validate_study_tracks(config, root=tmp_path)
    assert "historical_challenge_used_for_tuning" in {
        issue["code"] for issue in report["issues"]
    }


def test_domain_field_cannot_be_generic_required(tmp_path: Path) -> None:
    config = json.loads(
        (ROOT / "configs/two_track_study_guardrails_v1.json").read_text(
            encoding="utf-8"
        )
    )
    config["generic_track"]["universal_required_fields"].append(
        "compressive_strength_28d_mpa"
    )
    report = validate_study_tracks(config, root=ROOT)
    assert "domain_fields_in_generic_schema" in {
        issue["code"] for issue in report["issues"]
    }


def test_ablation_cannot_be_claimed_as_generalization() -> None:
    config = json.loads(
        (ROOT / "configs/two_track_study_guardrails_v1.json").read_text(
            encoding="utf-8"
        )
    )
    config["research_questions"]["RQ2_component_contribution"][
        "does_not_establish"
    ].remove("unseen_generalization")
    report = validate_study_tracks(config, root=ROOT)
    assert "ablation_overclaim" in {
        issue["code"] for issue in report["issues"]
    }


def test_compressive_strength_cannot_claim_cross_task_utility() -> None:
    config = json.loads(
        (ROOT / "configs/two_track_study_guardrails_v1.json").read_text(
            encoding="utf-8"
        )
    )
    config["research_questions"]["RQ3_cementitious_downstream_utility"][
        "does_not_establish"
    ].remove("cross_task_downstream_utility")
    report = validate_study_tracks(config, root=ROOT)
    assert "cementitious_downstream_overclaim" in {
        issue["code"] for issue in report["issues"]
    }


def test_cross_task_claim_requires_second_formal_task() -> None:
    config = json.loads(
        (ROOT / "configs/two_track_study_guardrails_v1.json").read_text(
            encoding="utf-8"
        )
    )
    config["research_questions"]["RQ4_cross_task_downstream_utility"][
        "currently_supported"
    ] = True
    report = validate_study_tracks(config, root=ROOT)
    assert "cross_task_utility_overclaim" in {
        issue["code"] for issue in report["issues"]
    }


def test_secondary_task_cannot_be_frozen_before_assessments() -> None:
    config = json.loads(
        (ROOT / "configs/two_track_study_guardrails_v1.json").read_text(
            encoding="utf-8"
        )
    )
    config["secondary_downstream_task"]["status"] = "frozen"
    config["secondary_downstream_task"]["selected_task"] = (
        "hydrometallurgical_recovery_yield"
    )
    config["secondary_downstream_task"]["formal_experiment"] = True
    report = validate_study_tracks(config, root=ROOT)
    assert "secondary_task_premature_freeze" in {
        issue["code"] for issue in report["issues"]
    }


def test_multi_algorithm_evaluation_cannot_claim_cross_domain_utility(
    tmp_path: Path,
) -> None:
    config = json.loads(
        (ROOT / "configs/two_track_study_guardrails_v1.json").read_text(
            encoding="utf-8"
        )
    )
    downstream_config_path = (
        ROOT / config["downstream_track"]["config"]
    )
    downstream_config = json.loads(
        downstream_config_path.read_text(encoding="utf-8")
    )
    downstream_config["multi_algorithm_evaluation"]["purpose"] = (
        "cross_domain_predictive_utility"
    )
    temporary_config = tmp_path / "downstream.json"
    temporary_config.write_text(
        json.dumps(downstream_config),
        encoding="utf-8",
    )
    config["downstream_track"]["config"] = str(temporary_config)
    report = validate_study_tracks(config, root=ROOT)
    assert "multi_algorithm_overclaim" in {
        issue["code"] for issue in report["issues"]
    }


def test_screening_stage_cannot_count_as_rq1_or_gold() -> None:
    config = json.loads(
        (ROOT / "configs/two_track_study_guardrails_v1.json").read_text(
            encoding="utf-8"
        )
    )
    config["fulltext_screening_stage"]["may_count_as_rq1"] = True
    config["fulltext_screening_stage"]["may_create_gold"] = True
    report = validate_study_tracks(config, root=ROOT)
    assert "screening_stage_overclaim" in {
        issue["code"] for issue in report["issues"]
    }


def test_screening_validation_cannot_block_primary_study() -> None:
    config = json.loads(
        (ROOT / "configs/two_track_study_guardrails_v1.json").read_text(
            encoding="utf-8"
        )
    )
    config["fulltext_screening_stage"]["blocks_primary_study"] = True
    report = validate_study_tracks(config, root=ROOT)
    assert "screening_stage_overclaim" in {
        issue["code"] for issue in report["issues"]
    }


def test_screening_development_paper_cannot_enter_validation(
    tmp_path: Path,
) -> None:
    config = json.loads(
        (ROOT / "configs/two_track_study_guardrails_v1.json").read_text(
            encoding="utf-8"
        )
    )
    screening_config_path = (
        ROOT / config["fulltext_screening_stage"]["config"]
    )
    screening_config = json.loads(
        screening_config_path.read_text(encoding="utf-8")
    )
    validation = tmp_path / "screening_validation.csv"
    validation.write_text(
        "paper_id,source_path,frozen_before_screening,"
        "human_reference_status,screening_output_path,notes\n"
        "10.1007/s12649-016-9819-3,x,true,adjudicated,y,leak\n",
        encoding="utf-8",
    )
    screening_config["validation_manifest"] = str(validation)
    screening_config["validation_status"] = "frozen"
    temporary_config = tmp_path / "screening_config.json"
    temporary_config.write_text(
        json.dumps(screening_config),
        encoding="utf-8",
    )
    config["fulltext_screening_stage"]["config"] = str(temporary_config)
    report = validate_study_tracks(config, root=ROOT)
    assert "screening_validation_development_overlap" in {
        issue["code"] for issue in report["issues"]
    }
