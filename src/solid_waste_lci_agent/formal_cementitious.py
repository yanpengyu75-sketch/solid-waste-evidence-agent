from __future__ import annotations

import hashlib
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any, Iterable


FORMAL_PIPELINE_PATHS = [
    "configs/cementitious_adaptation_v2.json",
    "configs/cementitious_unseen_v2.json",
    "configs/formal_cementitious_run_v1.json",
    "configs/cementitious_learning_curve_v1.json",
    "src/solid_waste_lci_agent/cementitious_adapter.py",
    "src/solid_waste_lci_agent/cementitious_dataset.py",
    "src/solid_waste_lci_agent/cementitious_schema.py",
    "src/solid_waste_lci_agent/formal_cementitious.py",
    "src/solid_waste_lci_agent/generic_agent.py",
    "src/solid_waste_lci_agent/llm_client.py",
    "src/solid_waste_lci_agent/prediction_study.py",
    "src/solid_waste_lci_agent/run_settings.py",
    "src/solid_waste_lci_agent/sample_size_planning.py",
    "scripts/assemble_formal_cementitious_candidates.py",
    "scripts/run_cementitious_adaptation_v2.py",
    "scripts/run_cementitious_unseen_v2.py",
    "scripts/run_exploratory_cementitious_learning_curve.py",
    "scripts/run_formal_cementitious_candidate_batch.py",
]


def assert_frozen_pipeline(
    *,
    root: Path,
    commit: str,
    paths: Iterable[str] = FORMAL_PIPELINE_PATHS,
) -> None:
    paths = list(paths)
    changed_since = subprocess.check_output(
        [
            "git",
            "diff",
            "--name-only",
            f"{commit}..HEAD",
            "--",
            *paths,
        ],
        cwd=root,
        text=True,
    ).strip()
    dirty = subprocess.check_output(
        ["git", "diff", "--name-only", "--", *paths],
        cwd=root,
        text=True,
    ).strip()
    staged = subprocess.check_output(
        ["git", "diff", "--cached", "--name-only", "--", *paths],
        cwd=root,
        text=True,
    ).strip()
    changed = sorted(
        set(
            item
            for block in (changed_since, dirty, staged)
            for item in block.splitlines()
            if item
        )
    )
    if changed:
        raise ValueError(
            "formal pipeline differs from frozen commit "
            f"{commit}: {changed}"
        )


def classify_cementitious_failure(review_items: Iterable[str]) -> str:
    message = " ".join(review_items)
    if "timed out" in message:
        return "model_timeout"
    if "embedded null byte" in message:
        return "transport_embedded_null"
    if "float_parsing" in message:
        return "numeric_schema_validation"
    if "validation error" in message.casefold():
        return "other_schema_validation"
    return "other"


def normalize_doi(value: str | None) -> str:
    normalized = (value or "").strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if normalized.startswith(prefix):
            normalized = normalized[len(prefix) :]
    return normalized


def resolved_source_path(root: Path, value: str | None) -> str:
    if not value:
        return ""
    return str((root / value).resolve())


def source_sha256(root: Path, row: dict[str, str]) -> str:
    declared = row.get("sha256", "").strip()
    if declared:
        return declared
    source_path = row.get("source_path", "").strip()
    if not source_path:
        return ""
    source = root / source_path
    if not source.exists():
        return ""
    return hashlib.sha256(source.read_bytes()).hexdigest()


def role_keys(
    rows: Iterable[dict[str, str]],
    *,
    root: Path,
) -> dict[str, set[str]]:
    keys = {
        "paper_id": set(),
        "doi": set(),
        "sha256": set(),
        "source_path": set(),
    }
    for row in rows:
        if row.get("paper_id"):
            keys["paper_id"].add(row["paper_id"].strip())
        doi = normalize_doi(row.get("doi") or row.get("paper_id"))
        if doi.startswith("10."):
            keys["doi"].add(doi)
        digest = source_sha256(root, row)
        if digest:
            keys["sha256"].add(digest)
        path = resolved_source_path(root, row.get("source_path"))
        if path:
            keys["source_path"].add(path)
    return keys


def merge_role_keys(
    role_rows: Iterable[Iterable[dict[str, str]]],
    *,
    root: Path,
) -> dict[str, set[str]]:
    merged = {
        "paper_id": set(),
        "doi": set(),
        "sha256": set(),
        "source_path": set(),
    }
    for rows in role_rows:
        current = role_keys(rows, root=root)
        for key in merged:
            merged[key].update(current[key])
    return merged


def _candidate_overlap_reasons(
    row: dict[str, str],
    *,
    root: Path,
    forbidden: dict[str, set[str]],
) -> list[str]:
    reasons = []
    paper_id = row.get("paper_id", "").strip()
    doi = normalize_doi(row.get("doi") or paper_id)
    digest = row.get("sha256", "").strip()
    path = resolved_source_path(root, row.get("local_path"))
    if paper_id and paper_id in forbidden["paper_id"]:
        reasons.append("paper_id")
    if doi and doi in forbidden["doi"]:
        reasons.append("doi")
    if digest and digest in forbidden["sha256"]:
        reasons.append("sha256")
    if path and path in forbidden["source_path"]:
        reasons.append("source_path")
    return reasons


def freeze_formal_candidates(
    recovery_rows: Iterable[dict[str, str]],
    metadata_rows: Iterable[dict[str, str]],
    *,
    root: Path,
    forbidden: dict[str, set[str]],
    frozen_code_commit: str,
    seed: int,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    metadata = {
        row["paper_id"].strip(): row
        for row in metadata_rows
        if row.get("paper_id")
    }
    selected = []
    exclusion_counts: Counter[str] = Counter()
    seen = {
        "paper_id": set(),
        "doi": set(),
        "sha256": set(),
        "source_path": set(),
    }
    verified_sources = 0
    for recovery in recovery_rows:
        if recovery.get("download_verification") != "verified_pdf":
            exclusion_counts["not_verified_pdf"] += 1
            continue
        verified_sources += 1
        source_path = recovery.get("local_path", "").strip()
        source = root / source_path
        if not source.exists():
            raise ValueError(
                f"verified source is missing: {recovery.get('paper_id')}"
            )
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if digest != recovery.get("sha256"):
            raise ValueError(
                f"verified source hash changed: {recovery.get('paper_id')}"
            )
        overlap_reasons = _candidate_overlap_reasons(
            recovery,
            root=root,
            forbidden=forbidden,
        )
        if overlap_reasons:
            for reason in overlap_reasons:
                exclusion_counts[f"forbidden_{reason}"] += 1
            continue
        paper_id = recovery["paper_id"].strip()
        doi = normalize_doi(recovery.get("doi") or paper_id)
        resolved_path = str(source.resolve())
        duplicate_reasons = []
        candidate_keys = {
            "paper_id": paper_id,
            "doi": doi,
            "sha256": digest,
            "source_path": resolved_path,
        }
        for key, value in candidate_keys.items():
            if value and value in seen[key]:
                duplicate_reasons.append(key)
        if duplicate_reasons:
            for reason in duplicate_reasons:
                exclusion_counts[f"duplicate_{reason}"] += 1
            continue
        for key, value in candidate_keys.items():
            if value:
                seen[key].add(value)
        meta = metadata.get(paper_id, {})
        rank_key = hashlib.sha256(
            f"{seed}|{paper_id}|{digest}".encode("utf-8")
        ).hexdigest()
        selected.append(
            {
                "paper_id": paper_id,
                "doi": doi,
                "title": recovery.get("title") or meta.get("title", ""),
                "journal": meta.get("journal", ""),
                "year": meta.get("year", ""),
                "waste_class": meta.get("waste_class", "other_solid_waste"),
                "author_group": meta.get("author_group_seed", ""),
                "relevance_score": meta.get("relevance_score", ""),
                "source_path": source_path,
                "sha256": digest,
                "retrieval_method": recovery.get("retrieval_method", ""),
                "recovery_manifest": recovery.get(
                    "_recovery_manifest",
                    "",
                ),
                "selection_rank_key": rank_key,
                "selection_basis": (
                    "byte-verified open PDF; title/abstract candidate; "
                    "selected without inspecting extraction output"
                ),
                "role": "formal_cementitious_candidate",
                "human_inclusion_status": "not_assessed",
                "used_for_tuning": "false",
                "may_modify_adapter": "false",
                "may_support_claim_before_gold": "false",
                "frozen_before_agent_run": "true",
                "frozen_code_commit": frozen_code_commit,
                "gold_status": "not_annotated",
                "agent_run_status": "not_run",
                "notes": (
                    "Machine-extraction candidate only; not formal inclusion "
                    "or accuracy evidence until blinded human Gold exists"
                ),
            }
        )
    selected.sort(key=lambda row: row["selection_rank_key"])
    for rank, row in enumerate(selected, start=1):
        row["selection_rank"] = rank
    waste_counts = Counter(row["waste_class"] for row in selected)
    retrieval_counts = Counter(row["retrieval_method"] for row in selected)
    audit = {
        "status": "formal_candidate_pool_frozen",
        "verified_recovery_rows": verified_sources,
        "selected_candidates": len(selected),
        "selection_seed": seed,
        "frozen_code_commit": frozen_code_commit,
        "human_screening_performed": False,
        "formal_included_papers": 0,
        "claim_support_before_gold": False,
        "exclusion_counts": dict(sorted(exclusion_counts.items())),
        "waste_class_counts": dict(sorted(waste_counts.items())),
        "retrieval_method_counts": dict(sorted(retrieval_counts.items())),
        "interpretation": (
            "The frozen pool contains previously unused, byte-verified "
            "machine-extraction candidates. It is not a human-screened "
            "included corpus and cannot support accuracy or downstream "
            "utility claims before blinded Gold evaluation."
        ),
    }
    return selected, audit


def audit_formal_candidate_manifest(
    rows: Iterable[dict[str, str]],
    *,
    root: Path,
    forbidden: dict[str, set[str]],
) -> dict[str, Any]:
    rows = list(rows)
    overlap = {
        "paper_id": [],
        "doi": [],
        "sha256": [],
        "source_path": [],
    }
    duplicate_counts: Counter[str] = Counter()
    seen = {key: set() for key in overlap}
    hash_mismatches = []
    flag_errors = []
    rank_values = []
    for row in rows:
        source = root / row["source_path"]
        digest = (
            hashlib.sha256(source.read_bytes()).hexdigest()
            if source.exists()
            else ""
        )
        values = {
            "paper_id": row["paper_id"].strip(),
            "doi": normalize_doi(row.get("doi") or row["paper_id"]),
            "sha256": row.get("sha256", ""),
            "source_path": str(source.resolve()),
        }
        for key, value in values.items():
            if value in seen[key]:
                duplicate_counts[key] += 1
            seen[key].add(value)
            if value and value in forbidden[key]:
                overlap[key].append(value)
        if not source.exists() or digest != row.get("sha256"):
            hash_mismatches.append(row["paper_id"])
        if (
            row.get("used_for_tuning") != "false"
            or row.get("may_modify_adapter") != "false"
            or row.get("may_support_claim_before_gold") != "false"
            or row.get("frozen_before_agent_run") != "true"
            or row.get("human_inclusion_status") != "not_assessed"
        ):
            flag_errors.append(row["paper_id"])
        rank_values.append(int(row["selection_rank"]))
    rank_is_contiguous = sorted(rank_values) == list(
        range(1, len(rows) + 1)
    )
    passed = not (
        any(overlap.values())
        or duplicate_counts
        or hash_mismatches
        or flag_errors
        or not rank_is_contiguous
    )
    return {
        "status": "passed" if passed else "failed",
        "rows": len(rows),
        "overlap": {
            key: sorted(set(values)) for key, values in overlap.items()
        },
        "duplicate_counts": dict(sorted(duplicate_counts.items())),
        "hash_mismatches": sorted(hash_mismatches),
        "flag_errors": sorted(flag_errors),
        "selection_rank_contiguous": rank_is_contiguous,
    }
