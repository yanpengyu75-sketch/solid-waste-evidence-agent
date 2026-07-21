from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_preservation_validation_v1.json"


FIELDS = [
    "selection_rank",
    "family_rank",
    "paper_id",
    "doi",
    "title",
    "journal",
    "publication_year",
    "process_family",
    "pdf_url",
    "oa_status",
    "decision_title_score",
    "decision_title_cues",
    "possible_review_title",
    "selection_key",
    "role",
    "used_for_tuning",
    "eligible_for_agent_input",
    "fulltext_decision_anchor_status",
    "read_status",
]


DECISION_CUES = {
    "optimal": 8,
    "optimum": 8,
    "optimization": 8,
    "best": 7,
    "highest": 6,
    "lowest": 6,
    "maximum": 6,
    "minimum": 6,
    "selective": 4,
    "selectivity": 4,
    "comparison": 4,
    "comparative": 4,
    "versus": 4,
    "effect of": 3,
    "influence of": 3,
    "performance": 2,
    "recovery": 2,
    "yield": 2,
    "life cycle": 2,
    "environmental": 2,
    "economic": 2,
}

REVIEW_CUES = (
    "review",
    "recent advances",
    "research progress",
    "current status",
    "future prospects",
    "perspective",
    "publication landscape",
)


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _normalise_doi(value: str) -> str:
    value = str(value or "").strip().casefold()
    for prefix in ("https://doi.org/", "http://doi.org/", "doi:"):
        if value.startswith(prefix):
            value = value[len(prefix) :]
    return value.rstrip(".,;:)]}'\"")


def _stable_key(seed: str, identity: str) -> str:
    return hashlib.sha256(f"{seed}|{identity}".encode()).hexdigest()


def _read_exclusions(
    paths: list[Path],
) -> tuple[set[str], set[str], set[str], set[str], dict[str, str]]:
    paper_ids: set[str] = set()
    dois: set[str] = set()
    source_paths: set[str] = set()
    source_hashes: set[str] = set()
    manifest_hashes: dict[str, str] = {}
    for path in paths:
        manifest_hashes[str(path.relative_to(ROOT))] = _sha(path)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                paper_id = str(
                    row.get("paper_id")
                    or row.get("candidate_id")
                    or ""
                ).strip()
                doi = _normalise_doi(row.get("doi", ""))
                source_path = str(
                    row.get("source_path")
                    or row.get("local_path")
                    or row.get("imported_path")
                    or ""
                ).strip()
                source_hash = str(
                    row.get("source_sha256")
                    or row.get("sha256")
                    or ""
                ).strip().casefold()
                if paper_id:
                    paper_ids.add(paper_id)
                if doi:
                    dois.add(doi)
                if source_path:
                    source_paths.add(source_path)
                if source_hash:
                    source_hashes.add(source_hash)
    return (
        paper_ids,
        dois,
        source_paths,
        source_hashes,
        manifest_hashes,
    )


def _title_score(title: str) -> tuple[int, list[str], bool]:
    normalized = " ".join(title.casefold().split())
    cues = [
        cue for cue in DECISION_CUES if cue in normalized
    ]
    score = sum(DECISION_CUES[cue] for cue in cues)
    possible_review = any(cue in normalized for cue in REVIEW_CUES)
    if possible_review:
        score -= 10
    return score, cues, possible_review


def build_candidate_frame(
    source_rows: list[dict[str, str]],
    config: dict[str, Any],
    *,
    excluded_paper_ids: set[str],
    excluded_dois: set[str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    exclusions: Counter[str] = Counter()
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seed = config["selection_seed"]
    for row in source_rows:
        paper_id = row["candidate_id"].strip()
        doi = _normalise_doi(row["doi"])
        if paper_id in excluded_paper_ids or doi in excluded_dois:
            exclusions["historical_role_overlap"] += 1
            continue
        if row["repository_history_status"] != (
            "not_found_in_repository_history"
        ):
            exclusions["repository_history_overlap"] += 1
            continue
        if row["machine_triage_status"] != "include_candidate":
            exclusions["machine_triage_not_include"] += 1
            continue
        if row["oa_status"] == "closed":
            exclusions["oa_status_closed"] += 1
            continue
        pdf_url = row["publisher_pdf_url"] or row["oa_url"]
        if not pdf_url:
            exclusions["no_open_url_in_metadata"] += 1
            continue
        score, cues, possible_review = _title_score(row["title"])
        grouped[row["process_family"]].append(
            {
                "paper_id": paper_id,
                "doi": doi,
                "title": row["title"],
                "journal": row["journal"],
                "publication_year": int(row["publication_year"]),
                "process_family": row["process_family"],
                "pdf_url": pdf_url,
                "oa_status": row["oa_status"],
                "decision_title_score": score,
                "decision_title_cues": "|".join(cues),
                "possible_review_title": possible_review,
                "selection_key": _stable_key(seed, paper_id or doi),
                "role": "prospective_decision_preservation_candidate",
                "used_for_tuning": False,
                "eligible_for_agent_input": False,
                "fulltext_decision_anchor_status": "pending",
                "read_status": "not_read",
            }
        )

    quotas = {
        family: int(value)
        for family, value in config["family_candidate_quotas"].items()
    }
    selected_by_family: dict[str, list[dict[str, Any]]] = {}
    insufficient: dict[str, dict[str, int]] = {}
    for family, quota in quotas.items():
        candidates = sorted(
            grouped.get(family, []),
            key=lambda item: (
                -int(item["decision_title_score"]),
                bool(item["possible_review_title"]),
                -int(item["publication_year"]),
                item["selection_key"],
            ),
        )
        selected_by_family[family] = candidates[:quota]
        if len(candidates) < quota:
            insufficient[family] = {
                "available": len(candidates),
                "required": quota,
            }

    output_rows: list[dict[str, Any]] = []
    family_ranks: Counter[str] = Counter()
    active = {
        family: list(rows)
        for family, rows in sorted(selected_by_family.items())
    }
    while any(active.values()):
        for family in sorted(active):
            if not active[family]:
                continue
            family_ranks[family] += 1
            row = active[family].pop(0)
            output_rows.append(
                {
                    "selection_rank": len(output_rows) + 1,
                    "family_rank": family_ranks[family],
                    **row,
                }
            )

    selected_ids = {row["paper_id"] for row in output_rows}
    selected_dois = {row["doi"] for row in output_rows}
    family_counts = Counter(
        row["process_family"] for row in output_rows
    )
    audit = {
        "audit_id": "decision_preservation_candidate_frame_v1",
        "generated_at": config["designed_at"],
        "source_candidate_count": len(source_rows),
        "candidate_frame_count": len(output_rows),
        "target_evaluable_decision_items": config[
            "target_evaluable_decision_items"
        ],
        "family_counts": dict(sorted(family_counts.items())),
        "exclusion_counts": dict(sorted(exclusions.items())),
        "insufficient_family_quotas": insufficient,
        "historical_paper_id_overlap": sorted(
            selected_ids & excluded_paper_ids
        ),
        "historical_doi_overlap": sorted(
            selected_dois & excluded_dois
        ),
        "all_not_used_for_tuning": all(
            row["used_for_tuning"] is False for row in output_rows
        ),
        "all_not_yet_agent_inputs": all(
            row["eligible_for_agent_input"] is False
            for row in output_rows
        ),
        "all_pending_fulltext_anchor_check": all(
            row["fulltext_decision_anchor_status"] == "pending"
            for row in output_rows
        ),
        "candidate_selection_is_not_final_inclusion": True,
        "freeze_valid": (
            not insufficient
            and len(output_rows) == int(config["candidate_frame_size"])
            and family_counts == Counter(quotas)
            and not (selected_ids & excluded_paper_ids)
            and not (selected_dois & excluded_dois)
            and len(selected_ids) == len(output_rows)
            and len(selected_dois) == len(output_rows)
        ),
        "claim_boundary": config["claim_boundary"],
    }
    return output_rows, audit


def _csv_bytes(rows: list[dict[str, Any]]) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue().encode("utf-8")


def _write_frozen(path: Path, content: bytes) -> None:
    if path.exists() and path.read_bytes() != content:
        raise RuntimeError(
            f"refusing to mutate frozen artifact: {path.relative_to(ROOT)}"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def main() -> int:
    config = _json(CONFIG)
    source_path = ROOT / config["source_candidate_manifest"]
    exclusion_paths = [
        ROOT / value
        for value in config["historical_exclusion_manifests"]
    ]
    (
        excluded_ids,
        excluded_dois,
        excluded_paths,
        excluded_hashes,
        manifest_hashes,
    ) = _read_exclusions(exclusion_paths)
    with source_path.open(encoding="utf-8-sig", newline="") as stream:
        source_rows = list(csv.DictReader(stream))
    rows, audit = build_candidate_frame(
        source_rows,
        config,
        excluded_paper_ids=excluded_ids,
        excluded_dois=excluded_dois,
    )
    manifest_content = _csv_bytes(rows)
    manifest_path = ROOT / config["candidate_manifest"]
    audit_path = ROOT / config["exclusion_audit"]
    audit.update(
        {
            "config_path": str(CONFIG.relative_to(ROOT)),
            "config_sha256": _sha(CONFIG),
            "source_manifest_sha256": _sha(source_path),
            "historical_exclusion_manifest_sha256": manifest_hashes,
            "historical_source_path_count": len(excluded_paths),
            "historical_source_sha256_count": len(excluded_hashes),
            "candidate_manifest_sha256": hashlib.sha256(
                manifest_content
            ).hexdigest(),
        }
    )
    _write_frozen(manifest_path, manifest_content)
    _write_frozen(
        audit_path,
        json.dumps(
            audit,
            ensure_ascii=False,
            indent=2,
        ).encode("utf-8"),
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if audit["freeze_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
