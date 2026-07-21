from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Iterable


REQUIRED_MANIFEST_COLUMNS = {
    "paper_id",
    "doi",
    "title",
    "journal",
    "year",
    "subdomain",
    "source_path",
    "gold_path",
    "development_status",
    "split",
    "gold_candidate",
    "author_group",
    "included",
    "notes",
}


@dataclass(frozen=True)
class ValidationIssue:
    severity: str
    code: str
    message: str
    paper_ids: tuple[str, ...] = ()


def parse_bool(value: str | bool | None) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in {"1", "true", "yes", "y"}


def normalize_doi(value: str | None) -> str:
    doi = str(value or "").strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if doi.startswith(prefix):
            doi = doi[len(prefix) :]
    return doi.strip()


def load_study_config(path: str | Path) -> dict[str, Any]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_paper_manifest(path: str | Path) -> list[dict[str, Any]]:
    manifest_path = Path(path)
    with manifest_path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        columns = set(reader.fieldnames or [])
        missing = REQUIRED_MANIFEST_COLUMNS - columns
        if missing:
            raise ValueError(
                "paper manifest is missing required columns: "
                + ", ".join(sorted(missing))
            )
        rows = []
        for raw in reader:
            row = {key: (value or "").strip() for key, value in raw.items()}
            row["doi"] = normalize_doi(row["doi"])
            row["included"] = parse_bool(row["included"])
            row["gold_candidate"] = parse_bool(row["gold_candidate"])
            rows.append(row)
    return rows


def _duplicates(
    rows: Iterable[dict[str, Any]], key: str, *, ignore_blank: bool = False
) -> dict[str, list[str]]:
    seen: dict[str, list[str]] = defaultdict(list)
    for row in rows:
        value = str(row.get(key, "")).strip()
        if ignore_blank and not value:
            continue
        seen[value].append(str(row.get("paper_id", "")))
    return {
        value: paper_ids
        for value, paper_ids in seen.items()
        if len(paper_ids) > 1
    }


def select_annotation_overlap(
    rows: Iterable[dict[str, Any]],
    *,
    fraction: float,
    seed: int,
) -> list[dict[str, Any]]:
    if not 0 <= fraction <= 1:
        raise ValueError("annotation overlap fraction must be between 0 and 1")
    candidates = [
        row
        for row in rows
        if row.get("included") and row.get("gold_candidate")
    ]
    by_subdomain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in candidates:
        key = str(row.get("subdomain") or "unspecified")
        by_subdomain[key].append(row)

    ranked_groups: dict[str, list[dict[str, Any]]] = {}
    quotas: dict[str, int] = {}
    remainders: list[tuple[float, str]] = []
    for subdomain, group in sorted(by_subdomain.items()):
        ranked_groups[subdomain] = sorted(
            group,
            key=lambda row: hashlib.sha256(
                f"{seed}|{subdomain}|{row['paper_id']}".encode("utf-8")
            ).hexdigest(),
        )
        exact_quota = len(group) * fraction
        quotas[subdomain] = math.floor(exact_quota)
        remainders.append((exact_quota - quotas[subdomain], subdomain))

    target_count = math.ceil(len(candidates) * fraction)
    remaining = target_count - sum(quotas.values())
    for _, subdomain in sorted(
        remainders,
        key=lambda item: (
            -item[0],
            hashlib.sha256(
                f"{seed}|quota|{item[1]}".encode("utf-8")
            ).hexdigest(),
        ),
    )[:remaining]:
        quotas[subdomain] += 1

    selected: list[dict[str, Any]] = []
    for subdomain, ranked in ranked_groups.items():
        selected.extend(ranked[: quotas[subdomain]])
    return sorted(selected, key=lambda row: row["paper_id"])


def validate_record_splits(
    records_path: str | Path,
    paper_rows: Iterable[dict[str, Any]],
) -> list[ValidationIssue]:
    paper_split = {
        row["paper_id"]: row["split"]
        for row in paper_rows
        if row.get("included")
    }
    issues: list[ValidationIssue] = []
    seen_splits: dict[str, set[str]] = defaultdict(set)
    with Path(records_path).open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        required = {"record_id", "paper_id", "split"}
        missing = required - set(reader.fieldnames or [])
        if missing:
            return [
                ValidationIssue(
                    "error",
                    "records_manifest_columns",
                    "records manifest is missing: "
                    + ", ".join(sorted(missing)),
                )
            ]
        for record in reader:
            paper_id = str(record.get("paper_id", "")).strip()
            split = str(record.get("split", "")).strip()
            seen_splits[paper_id].add(split)
            if paper_id not in paper_split:
                issues.append(
                    ValidationIssue(
                        "error",
                        "unknown_record_paper",
                        f"record references unknown paper {paper_id}",
                        (paper_id,),
                    )
                )
            elif paper_split[paper_id] != split:
                issues.append(
                    ValidationIssue(
                        "error",
                        "record_split_mismatch",
                        (
                            f"record split {split} differs from paper split "
                            f"{paper_split[paper_id]}"
                        ),
                        (paper_id,),
                    )
                )
    for paper_id, splits in seen_splits.items():
        if len(splits) > 1:
            issues.append(
                ValidationIssue(
                    "error",
                    "paper_records_cross_splits",
                    f"records from one paper occur in {sorted(splits)}",
                    (paper_id,),
                )
            )
    return issues


def audit_corpus_study(
    config: dict[str, Any],
    rows: list[dict[str, Any]],
    *,
    root: str | Path,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    root_path = Path(root)
    issues: list[ValidationIssue] = []
    included = [row for row in rows if row.get("included")]
    eligible_status = config["publication_eligible_status"]
    eligible = [
        row
        for row in included
        if row["development_status"] == eligible_status
    ]
    allowed_splits = set(config["allowed_splits"])
    official_splits = allowed_splits - {"unassigned"}
    sample_size = config.get("formal_sample_size", {})
    sample_size_status = sample_size.get(
        "status",
        "frozen_legacy" if "target_papers" in config else "not_defined",
    )
    target_value = sample_size.get(
        "minimum_publication_eligible_papers",
        config.get("target_papers"),
    )
    gold_target_value = sample_size.get(
        "minimum_gold_papers",
        config.get("gold_target_papers"),
    )
    target = int(target_value) if target_value is not None else None
    gold_target = (
        int(gold_target_value) if gold_target_value is not None else None
    )
    planned_split_counts = {
        str(key): int(value)
        for key, value in config.get("planned_split_counts", {}).items()
    }
    if planned_split_counts:
        if set(planned_split_counts) != official_splits:
            issues.append(
                ValidationIssue(
                    "error",
                    "planned_split_keys",
                    (
                        "planned split keys must exactly match official "
                        f"splits: {sorted(official_splits)}"
                    ),
                )
            )
        if target is None:
            issues.append(
                ValidationIssue(
                    "error",
                    "planned_split_without_sample_size",
                    "planned split counts require a frozen formal sample size",
                )
            )
        elif sum(planned_split_counts.values()) != target:
            issues.append(
                ValidationIssue(
                    "error",
                    "planned_split_total",
                    (
                        "planned split counts must sum to target_papers: "
                        f"{sum(planned_split_counts.values())} != {target}"
                    ),
                )
            )

    if not config["gold_isolation"].get(
        "agent_runtime_must_not_read_gold", False
    ):
        issues.append(
            ValidationIssue(
                "error",
                "gold_runtime_isolation_disabled",
                "Agent runtime must be configured not to read gold artifacts",
            )
        )

    generality = config.get("agent_generality", {})
    for key in (
        "core_change_requires_transfer_regression",
        "sealed_test_must_not_drive_agent_changes",
    ):
        if not generality.get(key, False):
            issues.append(
                ValidationIssue(
                    "error",
                    f"generality_guard_disabled_{key}",
                    f"Agent generality guard must remain enabled: {key}",
                )
            )
    if int(generality.get("minimum_transfer_process_families", 0)) < 3:
        issues.append(
            ValidationIssue(
                "error",
                "insufficient_transfer_families",
                "at least three process families are required for core regression",
            )
        )

    for key, ignore_blank in (("paper_id", False), ("doi", True)):
        for value, paper_ids in _duplicates(
            included, key, ignore_blank=ignore_blank
        ).items():
            issues.append(
                ValidationIssue(
                    "error",
                    f"duplicate_{key}",
                    f"duplicate {key}: {value}",
                    tuple(sorted(paper_ids)),
                )
            )

    forbidden_tokens = [
        token.lower()
        for token in config["gold_isolation"][
            "forbidden_source_path_tokens"
        ]
    ]
    for row in included:
        paper_id = row["paper_id"]
        split = row["split"]
        if split not in allowed_splits:
            issues.append(
                ValidationIssue(
                    "error",
                    "invalid_split",
                    f"invalid split {split}",
                    (paper_id,),
                )
            )
        if row["development_status"] == eligible_status:
            if split not in official_splits:
                issues.append(
                    ValidationIssue(
                        "error",
                        "eligible_paper_unassigned",
                        "publication-eligible paper must have an official split",
                        (paper_id,),
                    )
                )
        elif split != "unassigned":
            issues.append(
                ValidationIssue(
                    "error",
                    "development_paper_in_official_split",
                    "development/adaptation paper cannot enter official split",
                    (paper_id,),
                )
            )
        if row["gold_candidate"] and row["development_status"] != eligible_status:
            issues.append(
                ValidationIssue(
                    "error",
                    "ineligible_gold_candidate",
                    "only publication-eligible papers can be gold candidates",
                    (paper_id,),
                )
            )
        source_path = row["source_path"]
        gold_path = row["gold_path"]
        source_lower = source_path.lower()
        if any(token in source_lower for token in forbidden_tokens):
            issues.append(
                ValidationIssue(
                    "error",
                    "gold_leakage_in_source_path",
                    "Agent source path appears to reference a gold artifact",
                    (paper_id,),
                )
            )
        if source_path and not (root_path / source_path).exists():
            issues.append(
                ValidationIssue(
                    "error",
                    "missing_source",
                    f"source file does not exist: {source_path}",
                    (paper_id,),
                )
            )
        if source_path and gold_path:
            source_resolved = (root_path / source_path).resolve()
            gold_resolved = (root_path / gold_path).resolve()
            if source_resolved == gold_resolved:
                issues.append(
                    ValidationIssue(
                        "error",
                        "source_equals_gold",
                        "Agent source and gold artifact must be different files",
                        (paper_id,),
                    )
                )
        if gold_path:
            gold_root = (
                root_path
                / config["gold_isolation"].get(
                    "gold_root", "data/corpus/gold"
                )
            ).resolve()
            gold_resolved = (root_path / gold_path).resolve()
            if gold_root not in gold_resolved.parents:
                issues.append(
                    ValidationIssue(
                        "error",
                        "gold_outside_isolated_root",
                        (
                            "gold artifact must be stored below "
                            f"{gold_root.relative_to(root_path)}"
                        ),
                        (paper_id,),
                    )
                )

    group_splits: dict[str, set[str]] = defaultdict(set)
    group_papers: dict[str, list[str]] = defaultdict(list)
    for row in eligible:
        group = row["author_group"]
        if group:
            group_splits[group].add(row["split"])
            group_papers[group].append(row["paper_id"])
    for group, splits in group_splits.items():
        if len(splits) > 1:
            issues.append(
                ValidationIssue(
                    "error",
                    "author_group_leakage",
                    f"author group {group} crosses splits {sorted(splits)}",
                    tuple(sorted(group_papers[group])),
                )
            )

    records_manifest = config.get("records_manifest")
    if records_manifest:
        records_path = root_path / records_manifest
        if records_path.exists():
            issues.extend(validate_record_splits(records_path, rows))
        else:
            issues.append(
                ValidationIssue(
                    "warning",
                    "records_manifest_not_created",
                    f"records manifest not found: {records_manifest}",
                )
            )

    annotation_plan = config.get("human_annotation_plan")
    if annotation_plan is None:
        overlap_status = "frozen_legacy"
        overlap_fraction = float(config["annotation_overlap_fraction"])
        overlap_seed = int(config["annotation_overlap_seed"])
    else:
        overlap_status = str(
            annotation_plan.get("overlap_status", "not_defined")
        )
        overlap_fraction = annotation_plan.get("overlap_fraction")
        overlap_seed = annotation_plan.get("overlap_seed")
        if (
            annotation_plan.get("current_design")
            != "single_expert_blinded_reference_and_gold"
        ):
            issues.append(
                ValidationIssue(
                    "error",
                    "human_annotation_design_drift",
                    "current v1 annotation must remain single-expert and "
                    "blinded unless a protocol amendment is frozen",
                )
            )
        if (
            annotation_plan.get("second_qualified_annotator_status")
            != "confirmed"
            and (
                overlap_fraction is not None
                or overlap_seed is not None
                or annotation_plan.get("agreement_claim_allowed", False)
                or annotation_plan.get("adjudication_claim_allowed", False)
            )
        ):
            issues.append(
                ValidationIssue(
                    "error",
                    "unavailable_second_annotator_assumed",
                    "overlap, agreement and adjudication cannot be fixed "
                    "before a qualified second annotator is confirmed",
                )
            )

    if overlap_status in {"frozen", "frozen_legacy"}:
        if overlap_fraction is None or overlap_seed is None:
            issues.append(
                ValidationIssue(
                    "error",
                    "frozen_overlap_incomplete",
                    "a frozen overlap design requires fraction and seed",
                )
            )
            overlap = []
        else:
            overlap = select_annotation_overlap(
                eligible,
                fraction=float(overlap_fraction),
                seed=int(overlap_seed),
            )
    else:
        overlap = []
    split_counts = Counter(row["split"] for row in eligible)
    status_counts = Counter(row["development_status"] for row in included)
    subdomain_counts = Counter(row["subdomain"] for row in eligible)
    gold_candidates = sum(row["gold_candidate"] for row in eligible)
    split_remaining = {
        split: max(0, planned - split_counts.get(split, 0))
        for split, planned in planned_split_counts.items()
    }
    for split, planned in planned_split_counts.items():
        actual = split_counts.get(split, 0)
        if actual > planned:
            issues.append(
                ValidationIssue(
                    "error",
                    "split_exceeds_plan",
                    f"{split} contains {actual} papers; planned maximum is {planned}",
                )
            )
        elif actual < planned:
            issues.append(
                ValidationIssue(
                    "warning",
                    "split_target_not_met",
                    f"{split} requires {planned - actual} additional papers",
                )
            )

    if target is None:
        issues.append(
            ValidationIssue(
                "warning",
                "formal_sample_size_not_justified",
                "minimum publication-eligible sample size is pending "
                "learning-stability or power justification",
            )
        )
    elif len(eligible) < target:
        issues.append(
            ValidationIssue(
                "warning",
                "corpus_target_not_met",
                f"{target - len(eligible)} publication-eligible papers remain",
            )
        )
    if gold_target is None:
        issues.append(
            ValidationIssue(
                "warning",
                "gold_sample_size_not_justified",
                "minimum Gold sample size is pending precision or confidence "
                "interval justification",
            )
        )
    elif gold_candidates < gold_target:
        issues.append(
            ValidationIssue(
                "warning",
                "gold_target_not_met",
                f"{gold_target - gold_candidates} gold papers remain",
            )
        )

    report = {
        "study_id": config["study_id"],
        "config_version": config["version"],
        "primary_domain": config["primary_domain"],
        "manifest_rows": len(rows),
        "included_rows": len(included),
        "publication_eligible_papers": len(eligible),
        "discovery_candidate_pool_target": config.get(
            "discovery_candidate_pool_target"
        ),
        "formal_sample_size_status": sample_size_status,
        "target_papers": target,
        "papers_remaining": (
            max(0, target - len(eligible)) if target is not None else None
        ),
        "gold_candidates": gold_candidates,
        "gold_target_papers": gold_target,
        "gold_remaining": (
            max(0, gold_target - gold_candidates)
            if gold_target is not None
            else None
        ),
        "human_annotation_design": (
            annotation_plan.get("current_design")
            if annotation_plan
            else "legacy_overlap_design"
        ),
        "annotation_overlap_status": overlap_status,
        "annotation_overlap_fraction": overlap_fraction,
        "annotation_overlap_selected": len(overlap),
        "status_counts": dict(sorted(status_counts.items())),
        "split_counts": dict(sorted(split_counts.items())),
        "planned_split_counts": dict(sorted(planned_split_counts.items())),
        "split_remaining": dict(sorted(split_remaining.items())),
        "subdomain_counts": dict(sorted(subdomain_counts.items())),
        "error_count": sum(issue.severity == "error" for issue in issues),
        "warning_count": sum(
            issue.severity == "warning" for issue in issues
        ),
        "ready_for_sealed_evaluation": (
            sample_size_status == "frozen"
            and target is not None
            and gold_target is not None
            and len(eligible) >= target
            and gold_candidates >= gold_target
            and not any(issue.severity == "error" for issue in issues)
        ),
        "issues": [asdict(issue) for issue in issues],
    }
    return report, overlap


def write_overlap_manifest(
    rows: Iterable[dict[str, Any]], path: str | Path
) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "paper_id",
        "doi",
        "title",
        "subdomain",
        "split",
        "author_group",
    ]
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})
