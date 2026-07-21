from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from collections import Counter, defaultdict, deque
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = (
    ROOT / "configs/evidence_readiness_formal_retrieval_v1.json"
)
DEFAULT_MANIFEST = (
    ROOT / "data/corpus/evidence_readiness_v3/formal_manifest.csv"
)
DEFAULT_RESERVE = (
    ROOT / "data/corpus/evidence_readiness_v3/formal_retrieval_reserve.csv"
)
DEFAULT_JUSTIFICATION = (
    ROOT / "results/evidence_readiness_v3/sample_size_justification.json"
)
DEFAULT_AUDIT = (
    ROOT / "results/evidence_readiness_v3/formal_freeze_audit.json"
)


QUEUE_FIELDS = [
    "paper_id",
    "doi",
    "title",
    "process_family",
    "publication_year",
    "journal",
    "pdf_url",
    "oa_status",
    "repository_history_status",
    "selection_phase",
    "selection_rank",
    "family_rank",
    "used_for_tuning",
    "sealed_before_retrieval",
    "formal_inclusion_status",
    "formal_eligibility_status",
    "read_status",
]


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _sha_file(path: Path) -> str:
    return _sha_bytes(path.read_bytes())


def _normalise_doi(value: str) -> str:
    value = value.strip().lower()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if value.startswith(prefix):
            value = value[len(prefix) :]
    return value


def _stable_key(row: dict[str, str], seed: str) -> str:
    identity = row["candidate_id"] or _normalise_doi(row["doi"])
    return hashlib.sha256(f"{seed}|{identity}".encode()).hexdigest()


def _year_balanced(
    rows: list[dict[str, str]],
    *,
    seed: str,
) -> list[dict[str, str]]:
    by_year: dict[int, deque[dict[str, str]]] = defaultdict(deque)
    for row in rows:
        by_year[int(row["publication_year"])].append(row)
    for year, items in list(by_year.items()):
        by_year[year] = deque(
            sorted(items, key=lambda row: _stable_key(row, seed))
        )
    years = sorted(by_year, reverse=True)
    selected: list[dict[str, str]] = []
    while years:
        remaining: list[int] = []
        for year in years:
            if by_year[year]:
                selected.append(by_year[year].popleft())
            if by_year[year]:
                remaining.append(year)
        years = remaining
    return selected


def _read_exclusions(
    paths: list[Path],
) -> tuple[set[str], set[str], dict[str, str]]:
    paper_ids: set[str] = set()
    dois: set[str] = set()
    hashes: dict[str, str] = {}
    for path in paths:
        hashes[str(path.relative_to(ROOT))] = _sha_file(path)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                paper_id = row.get("paper_id", "").strip()
                doi = _normalise_doi(row.get("doi", ""))
                if paper_id:
                    paper_ids.add(paper_id)
                if doi:
                    dois.add(doi)
    return paper_ids, dois, hashes


def _queue_row(
    row: dict[str, str],
    *,
    phase: str,
    selection_rank: int,
    family_rank: int,
) -> dict[str, Any]:
    return {
        "paper_id": row["candidate_id"],
        "doi": _normalise_doi(row["doi"]),
        "title": row["title"],
        "process_family": row["process_family"],
        "publication_year": int(row["publication_year"]),
        "journal": row["journal"],
        "pdf_url": row["publisher_pdf_url"] or row["oa_url"],
        "oa_status": row["oa_status"],
        "repository_history_status": row["repository_history_status"],
        "selection_phase": phase,
        "selection_rank": selection_rank,
        "family_rank": family_rank,
        "used_for_tuning": False,
        "sealed_before_retrieval": True,
        "formal_inclusion_status": "not_assessed",
        "formal_eligibility_status": (
            "pending_verified_pdf_parsing_and_anchor_precheck"
        ),
        "read_status": "not_read",
    }


def build_freeze(
    config: dict[str, Any],
    source_rows: list[dict[str, str]],
    *,
    development_paper_ids: set[str],
    development_dois: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    quotas = {
        family: int(count)
        for family, count in config["primary_family_quotas"].items()
    }
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    exclusions: Counter[str] = Counter()
    for row in source_rows:
        paper_id = row["candidate_id"].strip()
        doi = _normalise_doi(row["doi"])
        if row["repository_history_status"] != (
            "not_found_in_repository_history"
        ):
            exclusions["known_in_repository_history"] += 1
            continue
        if paper_id in development_paper_ids or doi in development_dois:
            exclusions["development_manifest_overlap"] += 1
            continue
        if row["machine_triage_status"] != "include_candidate":
            exclusions["machine_triage_not_include"] += 1
            continue
        if row["oa_status"] == "closed":
            exclusions["oa_status_closed"] += 1
            continue
        if not (row["publisher_pdf_url"] or row["oa_url"]):
            exclusions["no_open_url_in_metadata"] += 1
            continue
        grouped[row["process_family"]].append(row)

    missing_families = sorted(set(quotas) - set(grouped))
    insufficient = {
        family: {
            "available": len(grouped.get(family, [])),
            "required": quota,
        }
        for family, quota in quotas.items()
        if len(grouped.get(family, [])) < quota
    }
    ordered: dict[str, list[dict[str, str]]] = {}
    primary_source: dict[str, list[dict[str, str]]] = {}
    reserve_source: dict[str, deque[dict[str, str]]] = {}
    for family in sorted(quotas):
        family_rows = _year_balanced(
            grouped.get(family, []),
            seed=f"{config['selection_seed']}|{family}",
        )
        ordered[family] = family_rows
        quota = quotas[family]
        primary_source[family] = family_rows[:quota]
        reserve_source[family] = deque(family_rows[quota:])

    primary: list[dict[str, Any]] = []
    family_ranks: Counter[str] = Counter()
    selection_rank = 0
    active = {
        family: deque(rows)
        for family, rows in primary_source.items()
    }
    while any(active.values()):
        for family in sorted(active):
            if not active[family]:
                continue
            selection_rank += 1
            family_ranks[family] += 1
            primary.append(
                _queue_row(
                    active[family].popleft(),
                    phase="primary_retrieval",
                    selection_rank=selection_rank,
                    family_rank=family_ranks[family],
                )
            )

    reserve: list[dict[str, Any]] = []
    reserve_rank = 0
    reserve_family_ranks: Counter[str] = Counter()
    while any(reserve_source.values()):
        for family in sorted(reserve_source):
            if not reserve_source[family]:
                continue
            reserve_rank += 1
            reserve_family_ranks[family] += 1
            reserve.append(
                _queue_row(
                    reserve_source[family].popleft(),
                    phase="reserve_topup",
                    selection_rank=reserve_rank,
                    family_rank=reserve_family_ranks[family],
                )
            )

    expected_primary = int(config["primary_retrieval_attempts"])
    primary_counts = Counter(row["process_family"] for row in primary)
    primary_ids = {row["paper_id"] for row in primary}
    primary_dois = {_normalise_doi(row["doi"]) for row in primary}
    reserve_ids = {row["paper_id"] for row in reserve}
    reserve_dois = {_normalise_doi(row["doi"]) for row in reserve}
    duplicate_primary_dois = len(primary_dois) != len(primary)
    audit = {
        "freeze_id": config["freeze_id"],
        "generated_at": config["designed_at"],
        "source_candidate_rows": len(source_rows),
        "eligible_after_exclusions": sum(len(rows) for rows in grouped.values()),
        "primary_queue_rows": len(primary),
        "reserve_queue_rows": len(reserve),
        "verified_fulltext_target": int(
            config["verified_fulltext_target"]
        ),
        "primary_retrieval_attempts": expected_primary,
        "target_margin_of_error": float(
            config["target_margin_of_error"]
        ),
        "primary_process_family_counts": dict(sorted(primary_counts.items())),
        "eligible_process_family_counts": {
            family: len(ordered[family]) for family in sorted(ordered)
        },
        "reserve_process_family_counts": dict(
            sorted(Counter(row["process_family"] for row in reserve).items())
        ),
        "publication_year_counts": dict(
            sorted(Counter(str(row["publication_year"]) for row in primary).items())
        ),
        "exclusion_counts": dict(sorted(exclusions.items())),
        "missing_process_families": missing_families,
        "insufficient_family_quotas": insufficient,
        "primary_development_overlap": sorted(
            primary_ids & development_paper_ids
        ),
        "primary_development_doi_overlap": sorted(
            primary_dois & development_dois
        ),
        "primary_reserve_paper_overlap": sorted(primary_ids & reserve_ids),
        "primary_reserve_doi_overlap": sorted(primary_dois & reserve_dois),
        "duplicate_primary_dois": duplicate_primary_dois,
        "all_primary_not_in_repository_history": all(
            row["repository_history_status"]
            == "not_found_in_repository_history"
            for row in primary
        ),
        "all_primary_sealed_and_not_used_for_tuning": all(
            row["sealed_before_retrieval"] is True
            and row["used_for_tuning"] is False
            for row in primary
        ),
        "formal_inclusion_completed": False,
        "retrieval_started": False,
        "freeze_valid": (
            not missing_families
            and not insufficient
            and len(primary) == expected_primary
            and primary_counts == Counter(quotas)
            and not duplicate_primary_dois
            and not (primary_ids & development_paper_ids)
            and not (primary_dois & development_dois)
            and not (primary_ids & reserve_ids)
            and not (primary_dois & reserve_dois)
        ),
        "claim_boundary": config["claim_boundary"],
    }
    return primary, reserve, audit


def _csv_bytes(rows: list[dict[str, Any]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=QUEUE_FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(
        payload,
        ensure_ascii=False,
        indent=2,
    ).encode("utf-8")


def _write_frozen(path: Path, content: bytes) -> None:
    if path.exists() and path.read_bytes() != content:
        raise RuntimeError(
            f"refusing to mutate frozen artifact: {path.relative_to(ROOT)}"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _resolve(path: str | Path) -> Path:
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Freeze the stratified formal full-text retrieval frame before "
            "any retrieval outcome is observed."
        )
    )
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--manifest", default=str(DEFAULT_MANIFEST))
    parser.add_argument("--reserve", default=str(DEFAULT_RESERVE))
    parser.add_argument(
        "--justification",
        default=str(DEFAULT_JUSTIFICATION),
    )
    parser.add_argument("--audit", default=str(DEFAULT_AUDIT))
    args = parser.parse_args()

    config_path = _resolve(args.config)
    config = _json(config_path)
    source_path = ROOT / config["source_manifest"]
    exclusion_paths = [
        ROOT / value
        for value in config["development_exclusion_manifests"]
    ]
    development_ids, development_dois, exclusion_hashes = (
        _read_exclusions(exclusion_paths)
    )
    with source_path.open(encoding="utf-8-sig", newline="") as stream:
        source_rows = list(csv.DictReader(stream))
    primary, reserve, audit = build_freeze(
        config,
        source_rows,
        development_paper_ids=development_ids,
        development_dois=development_dois,
    )
    if not audit["freeze_valid"]:
        print(json.dumps(audit, ensure_ascii=False, indent=2))
        return 2

    manifest_path = _resolve(args.manifest)
    reserve_path = _resolve(args.reserve)
    justification_path = _resolve(args.justification)
    audit_path = _resolve(args.audit)

    primary_content = _csv_bytes(primary)
    reserve_content = _csv_bytes(reserve)
    justification = {
        "justification_id": "evidence_readiness_sample_size_v1",
        "selected_at": config["designed_at"],
        "status": "frozen_before_retrieval",
        "primary_result": "cross-process evidence-readiness proportion",
        "candidate_population": int(config["candidate_population"]),
        "confidence_level": float(config["confidence_level"]),
        "assumed_proportion": float(config["assumed_proportion"]),
        "selected_margin_of_error": float(
            config["target_margin_of_error"]
        ),
        "verified_fulltext_target": int(
            config["verified_fulltext_target"]
        ),
        "primary_retrieval_attempts": int(
            config["primary_retrieval_attempts"]
        ),
        "retrieval_yield_basis": (
            "18-paper development pilot point estimate; reserve order was "
            "frozen prospectively because the pilot yield is uncertain"
        ),
        "formal_sample_size_selected": int(
            config["verified_fulltext_target"]
        ),
        "primary_queue_rows": len(primary),
        "reserve_queue_rows": len(reserve),
        "used_for_tuning": False,
        "human_reference_sample_size_selected": None,
        "human_reference_remains_deferred": True,
        "claim_boundary": (
            "The selected number controls precision for the Stage-1 "
            "cross-process readiness proportion. It is not by itself an "
            "Agent accuracy sample size and does not establish generalization."
        ),
    }
    justification_content = _json_bytes(justification)
    audit.update(
        {
            "source_manifest": str(source_path.relative_to(ROOT)),
            "source_manifest_sha256": _sha_file(source_path),
            "config_path": str(config_path.relative_to(ROOT)),
            "config_sha256": _sha_file(config_path),
            "development_exclusion_manifest_sha256": exclusion_hashes,
            "formal_manifest_path": str(manifest_path.relative_to(ROOT)),
            "formal_manifest_sha256": _sha_bytes(primary_content),
            "reserve_manifest_path": str(reserve_path.relative_to(ROOT)),
            "reserve_manifest_sha256": _sha_bytes(reserve_content),
            "sample_size_justification_path": str(
                justification_path.relative_to(ROOT)
            ),
            "sample_size_justification_sha256": _sha_bytes(
                justification_content
            ),
        }
    )
    audit_content = _json_bytes(audit)

    _write_frozen(manifest_path, primary_content)
    _write_frozen(reserve_path, reserve_content)
    _write_frozen(justification_path, justification_content)
    _write_frozen(audit_path, audit_content)
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
