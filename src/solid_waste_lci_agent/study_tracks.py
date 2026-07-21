from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


GENERIC_REQUIRED_COLUMNS = {
    "paper_id",
    "process_family",
    "source_path",
    "benchmark_role",
    "split",
    "used_for_tuning",
    "included",
    "notes",
}

EXPECTED_RESEARCH_QUESTIONS = {
    "RQ1_structured_extraction_transfer": {
        "evidence": "frozen_cross_process_extraction_benchmark",
        "claim_scope": "structured_extraction_transfer",
    },
    "RQ2_component_contribution": {
        "evidence": "generic_module_ablation_on_cross_process_benchmark",
        "claim_scope": "component_contribution_only",
    },
    "RQ3_cementitious_downstream_utility": {
        "evidence": "paper_grouped_28d_compressive_strength_prediction",
        "claim_scope": "cementitious_downstream_utility_only",
    },
    "RQ4_cross_task_downstream_utility": {
        "evidence": "second_non_cementitious_downstream_task",
        "claim_scope": "cross_task_downstream_utility",
    },
}

SECONDARY_TASK_PREREQUISITES = {
    "corpus_availability_assessment_completed",
    "target_and_field_definition_completed",
    "paper_grouped_split_feasibility_completed",
    "power_or_learning_stability_assessment_completed",
}

SCREENING_DEVELOPMENT_COLUMNS = {
    "paper_id",
    "source_path",
    "role",
    "used_to_modify_rules",
    "eligible_for_gold",
    "eligible_for_sealed_test",
    "notes",
}

SCREENING_VALIDATION_COLUMNS = {
    "paper_id",
    "source_path",
    "frozen_before_screening",
    "human_reference_status",
    "screening_output_path",
    "notes",
}

EXTRACTION_DEVELOPMENT_COLUMNS = {
    "paper_id",
    "source_path",
    "sha256",
    "role",
    "may_enter_gold",
    "may_enter_sealed_test",
    "may_count_as_rq1",
    "notes",
}

FORMAL_GENERIC_EVALUATION_COLUMNS = {
    "paper_id",
    "doi",
    "title",
    "journal",
    "publication_date",
    "process_family",
    "source_path",
    "sha256",
    "selection_basis",
    "frozen_before_agent_run",
    "freeze_commit",
    "used_for_tuning",
    "human_gold_status",
    "agent_run_status",
    "notes",
}


@dataclass(frozen=True)
class TrackIssue:
    severity: str
    code: str
    message: str
    paper_id: str = ""


def parse_bool(value: str | bool | None) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def normalize_doi(value: str | None) -> str:
    return (
        str(value or "")
        .strip()
        .casefold()
        .removeprefix("https://doi.org/")
        .removeprefix("http://doi.org/")
        .removeprefix("doi:")
        .strip()
    )


def read_csv(path: str | Path) -> tuple[list[dict[str, str]], set[str]]:
    with Path(path).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        return list(reader), set(reader.fieldnames or [])


def validate_study_tracks(
    guardrails: dict[str, Any],
    *,
    root: str | Path,
) -> dict[str, Any]:
    root_path = Path(root)
    issues: list[TrackIssue] = []
    generic = guardrails["generic_track"]
    formal_generic = guardrails.get("formal_generic_evaluation", {})
    downstream = guardrails["downstream_track"]
    research_questions = guardrails.get("research_questions", {})
    generic_manifest = root_path / generic["manifest"]
    downstream_manifest = root_path / downstream["manifest"]

    missing_rqs = sorted(set(EXPECTED_RESEARCH_QUESTIONS) - set(research_questions))
    extra_rqs = sorted(set(research_questions) - set(EXPECTED_RESEARCH_QUESTIONS))
    if missing_rqs or extra_rqs:
        issues.append(
            TrackIssue(
                "error",
                "research_question_set",
                "research questions must contain exactly the frozen four: "
                f"missing={missing_rqs}, extra={extra_rqs}",
            )
        )
    for rq_id, expected in EXPECTED_RESEARCH_QUESTIONS.items():
        rq = research_questions.get(rq_id, {})
        if any(rq.get(key) != value for key, value in expected.items()):
            issues.append(
                TrackIssue(
                    "error",
                    "research_question_claim_scope",
                    f"{rq_id} evidence or claim scope differs from the freeze",
                )
            )

    rq1 = research_questions.get("RQ1_structured_extraction_transfer", {})
    if (
        rq1.get("current_status") != "planned_not_completed"
        or rq1.get("currently_supported", True)
        or rq1.get("claim_condition")
        != "successful_frozen_cross_process_benchmark"
    ):
        issues.append(
            TrackIssue(
                "error",
                "generic_transfer_claim_state",
                "RQ1 is planned but cannot be presented as currently supported "
                "before the frozen cross-process benchmark succeeds",
            )
        )
    publication_plan = guardrails.get("publication_claim_plan", {})
    if (
        publication_plan.get("required_research_questions")
        != [
            "RQ1_structured_extraction_transfer",
            "RQ2_component_contribution",
            "RQ3_cementitious_downstream_utility",
        ]
        or publication_plan.get("optional_research_questions")
        != ["RQ4_cross_task_downstream_utility"]
        or not publication_plan.get(
            "optional_questions_may_remain_not_established", False
        )
    ):
        issues.append(
            TrackIssue(
                "error",
                "publication_claim_plan_drift",
                "RQ4 is optional and cannot be made a writing prerequisite; "
                "RQ1-RQ3 remain the required claim set",
            )
        )
    rq2 = research_questions.get("RQ2_component_contribution", {})
    if (
        rq2.get("current_status") != "planned_not_completed"
        or rq2.get("currently_supported", True)
        or rq2.get("claim_condition")
        != "successful_generic_module_ablation"
        or "unseen_generalization" not in rq2.get("does_not_establish", [])
    ):
        issues.append(
            TrackIssue(
                "error",
                "ablation_overclaim",
                "generic ablation may establish component contribution only, "
                "not unseen generalization",
            )
        )
    ablation_config_path = guardrails.get("generic_ablation_config", "")
    if not ablation_config_path:
        issues.append(
            TrackIssue(
                "error",
                "missing_generic_ablation_config",
                "RQ2 requires a versioned generic ablation config",
            )
        )
    else:
        ablation_config = json.loads(
            (root_path / ablation_config_path).read_text(encoding="utf-8")
        )
        if (
            ablation_config.get("research_question")
            != "RQ2_component_contribution"
            or ablation_config.get("claim_scope")
            != "component_contribution_only"
            or "unseen_generalization"
            not in ablation_config.get("does_not_establish", [])
            or "full_agent" not in ablation_config.get("variants", {})
        ):
            issues.append(
                TrackIssue(
                    "error",
                    "generic_ablation_scope_drift",
                    "generic ablation may measure component contribution only",
                )
            )
    rq3 = research_questions.get("RQ3_cementitious_downstream_utility", {})
    if (
        rq3.get("current_status") != "planned_not_completed"
        or rq3.get("currently_supported", True)
        or rq3.get("claim_condition")
        != "successful_paper_grouped_cementitious_prediction"
        or "cross_task_downstream_utility"
        not in rq3.get("does_not_establish", [])
    ):
        issues.append(
            TrackIssue(
                "error",
                "cementitious_downstream_overclaim",
                "compressive-strength prediction may establish cementitious "
                "downstream utility only",
            )
        )
    rq4 = research_questions.get("RQ4_cross_task_downstream_utility", {})
    if (
        rq4.get("currently_supported", True)
        or rq4.get("current_status") != "not_established"
        or rq4.get("claim_condition")
        != "successful_frozen_second_non_cementitious_task"
    ):
        issues.append(
            TrackIssue(
                "error",
                "cross_task_utility_overclaim",
                "cross-task downstream utility cannot be claimed before a "
                "second non-cementitious task is frozen and completed",
            )
        )

    if generic_manifest.resolve() == downstream_manifest.resolve():
        issues.append(
            TrackIssue(
                "error",
                "shared_manifest",
                "generic and downstream tracks must use separate manifests",
            )
        )

    generic_rows, columns = read_csv(generic_manifest)
    missing = GENERIC_REQUIRED_COLUMNS - columns
    if missing:
        issues.append(
            TrackIssue(
                "error",
                "generic_manifest_columns",
                "generic manifest is missing: " + ", ".join(sorted(missing)),
            )
        )

    included = [row for row in generic_rows if parse_bool(row["included"])]
    process_counts = Counter(row["process_family"] for row in included)
    if len(process_counts) < int(generic["minimum_process_families"]):
        issues.append(
            TrackIssue(
                "error",
                "generic_process_diversity",
                "generic benchmark has too few process families",
            )
        )
    for row in included:
        source = root_path / row["source_path"]
        if not source.exists():
            issues.append(
                TrackIssue(
                    "error",
                    "missing_generic_source",
                    f"source does not exist: {row['source_path']}",
                    row["paper_id"],
                )
            )
        if (
            row["benchmark_role"] == "frozen_historical_challenge"
            and parse_bool(row["used_for_tuning"])
        ):
            issues.append(
                TrackIssue(
                    "error",
                    "historical_challenge_used_for_tuning",
                    "frozen historical challenge cannot be used for tuning",
                    row["paper_id"],
                )
            )

    required = set(generic["universal_required_fields"])
    forbidden = set(generic["forbidden_domain_required_fields"])
    overlap = sorted(required & forbidden)
    if overlap:
        issues.append(
            TrackIssue(
                "error",
                "domain_fields_in_generic_schema",
                "domain-only fields are required by generic track: "
                + ", ".join(overlap),
            )
        )

    formal_generic_count = 0
    formal_generic_process_families = 0
    formal_generic_overlap_audit = {
        "paper_id": [],
        "doi": [],
        "sha256": [],
        "source_path": [],
    }
    formal_generic_exclusive_overlap_audit = {
        "paper_id": [],
        "doi": [],
        "sha256": [],
        "source_path": [],
    }
    formal_ids: set[str] = set()
    formal_dois: set[str] = set()
    formal_hashes: set[str] = set()
    formal_paths: set[str] = set()
    formal_manifest_value = formal_generic.get("manifest", "")
    if not formal_manifest_value:
        issues.append(
            TrackIssue(
                "error",
                "missing_formal_generic_manifest",
                "RQ1 requires a separately frozen formal generic candidate "
                "manifest",
            )
        )
        formal_generic_rows: list[dict[str, str]] = []
    else:
        formal_generic_rows, formal_columns = read_csv(
            root_path / formal_manifest_value
        )
        formal_generic_count = len(formal_generic_rows)
        formal_generic_process_families = len(
            {row["process_family"] for row in formal_generic_rows}
        )
        missing_formal_columns = (
            FORMAL_GENERIC_EVALUATION_COLUMNS - formal_columns
        )
        if missing_formal_columns:
            issues.append(
                TrackIssue(
                    "error",
                    "formal_generic_manifest_columns",
                    "formal generic manifest is missing: "
                    + ", ".join(sorted(missing_formal_columns)),
                )
            )
        if (
            formal_generic.get("status")
            != "frozen_before_agent_run_pending_human_gold"
            or formal_generic.get("role") != "rq1_candidate_benchmark"
            or not formal_generic.get(
                "may_run_agent_before_human_gold", False
            )
            or formal_generic.get("may_modify_generic_core", True)
            or not formal_generic.get(
                "human_gold_must_be_blinded_to_agent_output", False
            )
            or formal_generic.get(
                "may_support_claim_before_human_scoring", True
            )
            or formal_generic.get("formal_sample_size_status")
            != "pending_precision_justification"
        ):
            issues.append(
                TrackIssue(
                    "error",
                    "formal_generic_role_drift",
                    "formal generic candidates may be model-run before Gold "
                    "but cannot tune the core or support claims before blinded "
                    "human scoring",
                )
            )
        if formal_generic_process_families < int(
            formal_generic.get("minimum_process_families", 0)
        ):
            issues.append(
                TrackIssue(
                    "error",
                    "formal_generic_process_diversity",
                    "formal generic candidate set has too few process families",
                )
            )
        for row in formal_generic_rows:
            source = root_path / row["source_path"]
            if (
                not parse_bool(row["frozen_before_agent_run"])
                or parse_bool(row["used_for_tuning"])
                or row["human_gold_status"] != "not_annotated"
                or row["agent_run_status"] not in {
                    "not_run",
                    "completed",
                    "needs_review",
                    "abstained",
                    "failed",
                }
            ):
                issues.append(
                    TrackIssue(
                        "error",
                        "formal_generic_candidate_state",
                        "formal generic candidates must be frozen before the "
                        "Agent, unused for tuning and pending blinded Gold",
                        row["paper_id"],
                    )
                )
            if not source.exists():
                issues.append(
                    TrackIssue(
                        "error",
                        "missing_formal_generic_source",
                        f"formal generic source is missing: {source}",
                        row["paper_id"],
                    )
                )
            elif row.get("sha256"):
                digest = hashlib.sha256(source.read_bytes()).hexdigest()
                if digest != row["sha256"]:
                    issues.append(
                        TrackIssue(
                            "error",
                            "formal_generic_hash_mismatch",
                            "formal generic PDF differs from the frozen hash",
                            row["paper_id"],
                        )
                    )
        historical_ids = {row["paper_id"] for row in generic_rows}
        historical_dois = {
            normalize_doi(row.get("paper_id")) for row in generic_rows
        }
        historical_hashes = {
            hashlib.sha256(
                (root_path / row["source_path"]).read_bytes()
            ).hexdigest()
            for row in generic_rows
            if (root_path / row["source_path"]).exists()
        }
        historical_paths = {
            str((root_path / row["source_path"]).resolve())
            for row in generic_rows
        }
        formal_ids = {row["paper_id"] for row in formal_generic_rows}
        formal_dois = {
            normalize_doi(row.get("doi"))
            for row in formal_generic_rows
            if normalize_doi(row.get("doi"))
        }
        formal_hashes = {
            row["sha256"] for row in formal_generic_rows if row["sha256"]
        }
        formal_paths = {
            str((root_path / row["source_path"]).resolve())
            for row in formal_generic_rows
        }
        formal_generic_overlap_audit = {
            "paper_id": sorted(formal_ids & historical_ids),
            "doi": sorted(formal_dois & historical_dois),
            "sha256": sorted(formal_hashes & historical_hashes),
            "source_path": sorted(formal_paths & historical_paths),
        }
        if any(formal_generic_overlap_audit.values()):
            issues.append(
                TrackIssue(
                    "error",
                    "formal_generic_historical_overlap",
                    "formal generic candidates overlap historical generic "
                    f"papers: {formal_generic_overlap_audit}",
                )
            )

    downstream_config = json.loads(
        (root_path / downstream["config"]).read_text(encoding="utf-8")
    )
    downstream_rows, downstream_columns = read_csv(downstream_manifest)
    if "paper_id" not in downstream_columns:
        issues.append(
            TrackIssue(
                "error",
                "downstream_manifest_paper_id",
                "downstream manifest must contain paper_id",
            )
        )
    if downstream_config.get("study_track") != "downstream_prediction":
        issues.append(
            TrackIssue(
                "error",
                "downstream_track_type",
                "cementitious study must be labelled downstream_prediction",
            )
        )
    if (
        downstream_config.get("agent_generality", {}).get("domain_adapter")
        != downstream["adapter"]
    ):
        issues.append(
            TrackIssue(
                "error",
                "adapter_mismatch",
                "downstream adapter differs between frozen configs",
            )
        )
    adapter_config_path = downstream.get("adapter_config", "")
    if not adapter_config_path:
        issues.append(
            TrackIssue(
                "error",
                "missing_adapter_config",
                "cementitious adapter requires a versioned config",
            )
        )
    else:
        adapter_config = json.loads(
            (root_path / adapter_config_path).read_text(encoding="utf-8")
        )
        if (
            adapter_config.get("adapter") != downstream["adapter"]
            or adapter_config.get("track")
            != "downstream_prediction_only"
            or adapter_config.get("claim_boundary")
            != "cementitious_downstream_utility_only"
            or adapter_config.get("methods")
            != ["direct_llm", "schema_only_llm", "full_agent"]
            or adapter_config.get("development_manifest")
            != downstream.get("adapter_development_manifest")
            or not adapter_config.get("screening_validation_reuse_forbidden")
            or adapter_config.get("sealed_test_may_drive_changes", True)
            or not adapter_config.get("gold_runtime_access_forbidden")
            or adapter_config.get("target_definition", {}).get(
                "exact_age_days"
            )
            != 28
        ):
            issues.append(
                TrackIssue(
                    "error",
                    "adapter_config_drift",
                    "cementitious extraction adapter differs from the "
                    "frozen downstream-only design",
                )
            )
    downstream_claim_scope = downstream_config.get("claim_scope", {})
    if (
        downstream_claim_scope.get("supported")
        != ["cementitious_downstream_utility"]
        or "cross_task_downstream_utility"
        not in downstream_claim_scope.get("not_supported", [])
        or "cross_domain_predictive_utility"
        not in downstream_claim_scope.get("not_supported", [])
    ):
        issues.append(
            TrackIssue(
                "error",
                "downstream_claim_scope",
                "the 28-day strength study must remain a cementitious-only "
                "downstream utility experiment",
            )
        )
    multi_algorithm = downstream_config.get("multi_algorithm_evaluation", {})
    if (
        multi_algorithm.get("purpose")
        != "algorithm_choice_robustness_within_cementitious_domain"
        or "cross_task_downstream_utility"
        not in multi_algorithm.get("does_not_establish", [])
        or "cross_domain_predictive_utility"
        not in multi_algorithm.get("does_not_establish", [])
    ):
        issues.append(
            TrackIssue(
                "error",
                "multi_algorithm_overclaim",
                "multiple algorithms test algorithm-choice robustness within "
                "the cementitious domain, not cross-domain or cross-task utility",
            )
        )
    if downstream.get("may_modify_generic_core_from_prediction_error", True):
        issues.append(
            TrackIssue(
                "error",
                "prediction_can_modify_generic_core",
                "prediction error must not directly modify generic core",
            )
        )
    if generic.get("historical_challenges_are_unseen_evidence", True):
        issues.append(
            TrackIssue(
                "error",
                "historical_challenge_claimed_unseen",
                "previously viewed historical challenges are not unseen evidence",
            )
        )
    if generic.get("unseen_generalization_status") != "not_established":
        issues.append(
            TrackIssue(
                "error",
                "unseen_generalization_overclaim",
                "formal unseen generalization has not been established",
            )
        )

    secondary = guardrails.get("secondary_downstream_task", {})
    secondary_prerequisites = set(secondary.get("required_before_freeze", []))
    if (
        secondary.get("status") != "candidate_not_frozen"
        or secondary.get("selected_task") is not None
        or secondary.get("formal_experiment", True)
        or secondary.get("corpus_availability_assessment") != "not_completed"
        or secondary.get("power_or_stability_assessment") != "not_completed"
        or not SECONDARY_TASK_PREREQUISITES.issubset(secondary_prerequisites)
    ):
        issues.append(
            TrackIssue(
                "error",
                "secondary_task_premature_freeze",
                "the second downstream task must remain an unselected candidate "
                "until corpus availability and power or learning stability are "
                "assessed",
            )
        )

    screening_stage = guardrails.get("fulltext_screening_stage", {})
    screening_config_path = screening_stage.get("config", "")
    screening_development_count = 0
    screening_validation_count = 0
    extraction_development_count = 0
    screening_adapter_overlap_audit = {
        "paper_id": [],
        "doi": [],
        "sha256": [],
        "source_path": [],
    }
    if not screening_config_path:
        issues.append(
            TrackIssue(
                "error",
                "missing_screening_config",
                "full-text screening stage must have a versioned config",
            )
        )
    else:
        screening_config = json.loads(
            (root_path / screening_config_path).read_text(encoding="utf-8")
        )
        if (
            screening_stage.get("role") != "candidate_prioritization_only"
            or screening_stage.get("may_count_as_rq1", True)
            or screening_stage.get("may_create_gold", True)
            or screening_stage.get("may_enter_sealed_test", True)
            or screening_stage.get("validation_role")
            != "optional_supplementary"
            or screening_stage.get("blocks_primary_study", True)
            or screening_config.get("purpose")
            != "candidate_prioritization_for_human_fulltext_review"
            or screening_config.get("may_define_formal_inclusion", True)
            or screening_config.get("may_count_as_rq1_extraction_result", True)
            or screening_config.get("may_create_gold_labels", True)
            or screening_config.get("may_enter_sealed_test", True)
            or screening_config.get("validation_role")
            != "optional_supplementary"
            or screening_config.get("blocks_primary_study", True)
        ):
            issues.append(
                TrackIssue(
                    "error",
                    "screening_stage_overclaim",
                    "regex full-text screening is candidate prioritization "
                    "only and cannot define formal inclusion, RQ1, Gold or "
                    "sealed-test evidence",
                )
            )

        development_rows, development_columns = read_csv(
            root_path / screening_config["development_manifest"]
        )
        screening_development_count = len(development_rows)
        if SCREENING_DEVELOPMENT_COLUMNS - development_columns:
            issues.append(
                TrackIssue(
                    "error",
                    "screening_development_columns",
                    "screening development manifest is missing required columns",
                )
            )
        development_ids: set[str] = set()
        for row in development_rows:
            development_ids.add(row["paper_id"])
            if (
                row["role"] != screening_config["development_role"]
                or not parse_bool(row["used_to_modify_rules"])
                or parse_bool(row["eligible_for_gold"])
                or parse_bool(row["eligible_for_sealed_test"])
            ):
                issues.append(
                    TrackIssue(
                        "error",
                        "screening_development_leakage",
                        "papers used to modify screening rules must remain "
                        "pilot_screening_development and be ineligible for "
                        "Gold or sealed testing",
                        row["paper_id"],
                    )
                )

        validation_rows, validation_columns = read_csv(
            root_path / screening_config["validation_manifest"]
        )
        screening_validation_count = len(validation_rows)
        if SCREENING_VALIDATION_COLUMNS - validation_columns:
            issues.append(
                TrackIssue(
                    "error",
                    "screening_validation_columns",
                    "screening validation manifest is missing required columns",
                )
            )
        overlap_ids = sorted(
            development_ids
            & {row["paper_id"] for row in validation_rows}
        )
        if overlap_ids:
            issues.append(
                TrackIssue(
                    "error",
                    "screening_validation_development_overlap",
                    "screening-validation papers cannot overlap rule-development "
                    f"papers: {overlap_ids}",
                )
            )
        if (
            screening_config.get("validation_status") == "not_selected"
            and validation_rows
        ):
            issues.append(
                TrackIssue(
                    "error",
                    "screening_validation_not_frozen",
                    "validation rows cannot be populated while validation "
                    "status is not_selected",
                )
            )
        if screening_config.get("validation_status") in {
            "frozen_pending_human_reference",
            "deferred_optional_no_claim",
        }:
            if len(validation_rows) != int(
                screening_config.get("validation_target", 0)
            ):
                issues.append(
                    TrackIssue(
                        "error",
                        "screening_validation_target",
                        "frozen screening-validation count differs from target",
                    )
                )
            expected_commit = screening_config.get("screening_code_commit")
            for row in validation_rows:
                source = root_path / row["source_path"]
                if not parse_bool(row["frozen_before_screening"]):
                    issues.append(
                        TrackIssue(
                            "error",
                            "screening_validation_not_prefrozen",
                            "validation paper was not marked frozen before "
                            "screening",
                            row["paper_id"],
                        )
                    )
                if row.get("screening_code_commit") != expected_commit:
                    issues.append(
                        TrackIssue(
                            "error",
                            "screening_validation_code_drift",
                            "validation paper is not tied to the frozen "
                            "screening code commit",
                            row["paper_id"],
                        )
                    )
                if row["human_reference_status"] != "not_annotated":
                    issues.append(
                        TrackIssue(
                            "error",
                            "screening_reference_state",
                            "human reference status changed before the "
                            "reference annotation protocol was completed",
                            row["paper_id"],
                        )
                    )
                if not source.exists():
                    issues.append(
                        TrackIssue(
                            "error",
                            "missing_screening_validation_source",
                            f"screening validation source is missing: {source}",
                            row["paper_id"],
                        )
                    )
                elif row.get("sha256"):
                    digest = hashlib.sha256(source.read_bytes()).hexdigest()
                    if digest != row["sha256"]:
                        issues.append(
                            TrackIssue(
                                "error",
                                "screening_validation_hash_mismatch",
                                "screening validation PDF differs from the "
                                "frozen hash",
                                row["paper_id"],
                            )
                        )

        extraction_manifest_path = downstream.get(
            "adapter_development_manifest", ""
        )
        if not extraction_manifest_path:
            issues.append(
                TrackIssue(
                    "error",
                    "missing_adapter_development_manifest",
                    "downstream adapter development requires a separate "
                    "versioned manifest",
                )
            )
        else:
            extraction_rows, extraction_columns = read_csv(
                root_path / extraction_manifest_path
            )
            extraction_development_count = len(extraction_rows)
            if EXTRACTION_DEVELOPMENT_COLUMNS - extraction_columns:
                issues.append(
                    TrackIssue(
                        "error",
                        "adapter_development_columns",
                        "adapter development manifest is missing required "
                        "columns",
                    )
                )
            extraction_ids = {
                row["paper_id"] for row in extraction_rows
            }
            validation_ids = {
                row["paper_id"] for row in validation_rows
            }
            validation_dois = {
                normalize_doi(row.get("doi"))
                for row in validation_rows
                if normalize_doi(row.get("doi"))
            }
            extraction_dois = {
                normalize_doi(row.get("doi"))
                for row in extraction_rows
                if normalize_doi(row.get("doi"))
            }
            validation_hashes = {
                row.get("sha256", "")
                for row in validation_rows
                if row.get("sha256")
            }
            extraction_hashes = {
                row.get("sha256", "")
                for row in extraction_rows
                if row.get("sha256")
            }
            validation_paths = {
                str((root_path / row["source_path"]).resolve())
                for row in validation_rows
            }
            extraction_paths = {
                str((root_path / row["source_path"]).resolve())
                for row in extraction_rows
            }
            formal_generic_exclusive_overlap_audit = {
                "paper_id": sorted(
                    formal_ids & (validation_ids | extraction_ids)
                ),
                "doi": sorted(
                    formal_dois & (validation_dois | extraction_dois)
                ),
                "sha256": sorted(
                    formal_hashes
                    & (validation_hashes | extraction_hashes)
                ),
                "source_path": sorted(
                    formal_paths & (validation_paths | extraction_paths)
                ),
            }
            if any(formal_generic_exclusive_overlap_audit.values()):
                issues.append(
                    TrackIssue(
                        "error",
                        "formal_generic_exclusive_role_overlap",
                        "formal generic candidates cannot reuse screening "
                        "validation or cementitious adapter papers: "
                        f"{formal_generic_exclusive_overlap_audit}",
                    )
                )
            screening_adapter_overlap_audit = {
                "paper_id": sorted(validation_ids & extraction_ids),
                "doi": sorted(validation_dois & extraction_dois),
                "sha256": sorted(validation_hashes & extraction_hashes),
                "source_path": sorted(validation_paths & extraction_paths),
            }
            if any(screening_adapter_overlap_audit.values()):
                issues.append(
                    TrackIssue(
                        "error",
                        "screening_validation_adapter_multikey_overlap",
                        "screening validation and adapter development overlap "
                        "by paper_id, DOI, PDF hash or resolved source path: "
                        f"{screening_adapter_overlap_audit}",
                    )
                )
            generic_ids = {row["paper_id"] for row in generic_rows}
            downstream_ids = {
                row["paper_id"] for row in downstream_rows
            }
            for overlap_code, overlap_values in (
                (
                    "screening_validation_adapter_overlap",
                    validation_ids & extraction_ids,
                ),
                (
                    "screening_validation_generic_overlap",
                    validation_ids & generic_ids,
                ),
                (
                    "screening_validation_downstream_overlap",
                    validation_ids & downstream_ids,
                ),
            ):
                if overlap_values:
                    issues.append(
                        TrackIssue(
                            "error",
                            overlap_code,
                            "screening-validation papers have an exclusive "
                            "screening role and cannot be reused: "
                            f"{sorted(overlap_values)}",
                        )
                    )
            if (
                not screening_stage.get("validation_role_exclusive", False)
                or screening_stage.get(
                    "validation_may_design_adapter", True
                )
            ):
                issues.append(
                    TrackIssue(
                        "error",
                        "screening_validation_role_not_exclusive",
                        "screening-validation papers may only evaluate "
                        "full-text screening",
                    )
                )
            for row in extraction_rows:
                source = root_path / row["source_path"]
                if (
                    row["role"]
                    != "cementitious_extraction_development"
                    or parse_bool(row["may_enter_gold"])
                    or parse_bool(row["may_enter_sealed_test"])
                    or parse_bool(row["may_count_as_rq1"])
                ):
                    issues.append(
                        TrackIssue(
                            "error",
                            "adapter_development_role",
                            "adapter development papers cannot enter Gold, "
                            "sealed testing or RQ1",
                            row["paper_id"],
                        )
                    )
                if not source.exists():
                    issues.append(
                        TrackIssue(
                            "error",
                            "missing_adapter_development_source",
                            f"adapter development source is missing: {source}",
                            row["paper_id"],
                        )
                    )
                elif row.get("sha256"):
                    digest = hashlib.sha256(source.read_bytes()).hexdigest()
                    if digest != row["sha256"]:
                        issues.append(
                            TrackIssue(
                                "error",
                                "adapter_development_hash_mismatch",
                                "adapter development PDF differs from the "
                                "registered hash",
                                row["paper_id"],
                            )
                        )

    log_rows, log_columns = read_csv(root_path / guardrails["change_log"])
    required_log = {"date", "commit", "scope", "summary", "evidence"}
    if required_log - log_columns:
        issues.append(
            TrackIssue(
                "error",
                "change_log_columns",
                "study change log is missing required columns",
            )
        )
    allowed_scopes = set(guardrails["allowed_change_scopes"])
    for row in log_rows:
        if row["scope"] not in allowed_scopes:
            issues.append(
                TrackIssue(
                    "error",
                    "invalid_change_scope",
                    f"invalid change scope: {row['scope']}",
                )
            )

    return {
        "guardrail_id": guardrails["guardrail_id"],
        "generic_manifest": generic["manifest"],
        "downstream_manifest": downstream["manifest"],
        "generic_papers": len(included),
        "generic_process_families": len(process_counts),
        "process_family_counts": dict(sorted(process_counts.items())),
        "historical_challenge_papers": sum(
            row["benchmark_role"] == "frozen_historical_challenge"
            for row in included
        ),
        "formal_unseen_generalization": False,
        "formal_generic_candidate_papers": formal_generic_count,
        "formal_generic_candidate_process_families": (
            formal_generic_process_families
        ),
        "formal_generic_candidate_status": formal_generic.get("status"),
        "formal_generic_overlap_audit": formal_generic_overlap_audit,
        "formal_generic_exclusive_overlap_audit": (
            formal_generic_exclusive_overlap_audit
        ),
        "formal_generic_human_gold_completed": 0,
        "formal_generic_may_support_claims": False,
        "research_question_claims": {
            rq_id: {
                "claim_scope": research_questions.get(rq_id, {}).get(
                    "claim_scope"
                ),
                "currently_supported": research_questions.get(rq_id, {}).get(
                    "currently_supported"
                ),
                "current_status": research_questions.get(rq_id, {}).get(
                    "current_status"
                ),
            }
            for rq_id in EXPECTED_RESEARCH_QUESTIONS
        },
        "secondary_downstream_task_status": secondary.get("status"),
        "cross_task_downstream_utility_currently_supported": bool(
            rq4.get("currently_supported", False)
        ),
        "screening_development_papers": screening_development_count,
        "screening_validation_papers": screening_validation_count,
        "screening_validation_status": (
            screening_config.get("validation_status")
            if screening_config_path
            else None
        ),
        "screening_validation_role": (
            screening_config.get("validation_role")
            if screening_config_path
            else None
        ),
        "screening_validation_blocks_primary_study": (
            screening_config.get("blocks_primary_study")
            if screening_config_path
            else None
        ),
        "cementitious_extraction_development_papers": (
            extraction_development_count
        ),
        "screening_adapter_overlap_audit": (
            screening_adapter_overlap_audit
        ),
        "screening_counts_as_rq1": False,
        "change_log_entries": len(log_rows),
        "error_count": sum(issue.severity == "error" for issue in issues),
        "warning_count": sum(issue.severity == "warning" for issue in issues),
        "passes": not any(issue.severity == "error" for issue in issues),
        "issues": [asdict(issue) for issue in issues],
    }
