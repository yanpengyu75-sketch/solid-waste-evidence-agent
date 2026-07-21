from __future__ import annotations

import csv
import hashlib
import io
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

try:
    from scripts.freeze_decision_preservation_candidate_frame import (
        _normalise_doi,
        _read_exclusions,
        _stable_key,
        _title_score,
    )
except ModuleNotFoundError:
    from freeze_decision_preservation_candidate_frame import (
        _normalise_doi,
        _read_exclusions,
        _stable_key,
        _title_score,
    )


ROOT = Path(__file__).resolve().parents[1]
CONFIG = (
    ROOT / "configs/decision_preservation_retrieval_reserve_v1.json"
)


FIELDS = [
    "reserve_rank",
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


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_reserve(
    source_rows: list[dict[str, str]],
    *,
    primary_ids: set[str],
    primary_dois: set[str],
    excluded_ids: set[str],
    excluded_dois: set[str],
    selection_seed: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    exclusions: Counter[str] = Counter()
    for row in source_rows:
        paper_id = row["candidate_id"].strip()
        doi = _normalise_doi(row["doi"])
        if paper_id in primary_ids or doi in primary_dois:
            exclusions["wave1_candidate"] += 1
            continue
        if paper_id in excluded_ids or doi in excluded_dois:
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
                "selection_key": _stable_key(
                    selection_seed,
                    paper_id or doi,
                ),
                "role": (
                    "prospective_decision_preservation_retrieval_reserve"
                ),
                "used_for_tuning": False,
                "eligible_for_agent_input": False,
                "fulltext_decision_anchor_status": "pending",
                "read_status": "not_read",
            }
        )

    for family in grouped:
        grouped[family] = sorted(
            grouped[family],
            key=lambda item: (
                -int(item["decision_title_score"]),
                bool(item["possible_review_title"]),
                -int(item["publication_year"]),
                item["selection_key"],
            ),
        )

    rows: list[dict[str, Any]] = []
    family_ranks: Counter[str] = Counter()
    while any(grouped.values()):
        for family in sorted(grouped):
            if not grouped[family]:
                continue
            family_ranks[family] += 1
            rows.append(
                {
                    "reserve_rank": len(rows) + 1,
                    "family_rank": family_ranks[family],
                    **grouped[family].pop(0),
                }
            )

    ids = {row["paper_id"] for row in rows}
    dois = {row["doi"] for row in rows}
    audit = {
        "audit_id": "decision_preservation_retrieval_reserve_freeze_v1",
        "reserve_count": len(rows),
        "family_counts": dict(
            sorted(Counter(row["process_family"] for row in rows).items())
        ),
        "exclusion_counts": dict(sorted(exclusions.items())),
        "wave1_paper_id_overlap": sorted(ids & primary_ids),
        "wave1_doi_overlap": sorted(dois & primary_dois),
        "historical_paper_id_overlap": sorted(ids & excluded_ids),
        "historical_doi_overlap": sorted(dois & excluded_dois),
        "all_not_used_for_tuning": all(
            row["used_for_tuning"] is False for row in rows
        ),
        "all_pending_fulltext_anchor_check": all(
            row["fulltext_decision_anchor_status"] == "pending"
            for row in rows
        ),
        "freeze_valid": (
            bool(rows)
            and len(ids) == len(rows)
            and len(dois) == len(rows)
            and not (ids & primary_ids)
            and not (dois & primary_dois)
            and not (ids & excluded_ids)
            and not (dois & excluded_dois)
        ),
    }
    return rows, audit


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
    parent_config_path = ROOT / config["parent_protocol"]
    parent = _json(parent_config_path)
    source_path = ROOT / config["source_candidate_manifest"]
    primary_path = ROOT / config["wave1_candidate_manifest"]
    wave1_audit_path = ROOT / config["wave1_retrieval_audit"]
    with primary_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        primary = list(csv.DictReader(stream))
    with source_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        source = list(csv.DictReader(stream))
    exclusion_paths = [
        ROOT / value
        for value in parent["historical_exclusion_manifests"]
    ]
    excluded_ids, excluded_dois, _, _, exclusion_hashes = (
        _read_exclusions(exclusion_paths)
    )
    rows, audit = build_reserve(
        source,
        primary_ids={row["paper_id"] for row in primary},
        primary_dois={
            _normalise_doi(row["doi"]) for row in primary
        },
        excluded_ids=excluded_ids,
        excluded_dois=excluded_dois,
        selection_seed=config["selection_seed"],
    )
    wave1_audit = _json(wave1_audit_path)
    content = _csv_bytes(rows)
    audit.update(
        {
            "generated_at": config["designed_at"],
            "freeze_timing": config["status"],
            "reason_for_reserve": config["reason_for_reserve"],
            "wave1_verified_pdf_count": wave1_audit["verified_pdf"],
            "wave1_attempted_count": wave1_audit["attempted"],
            "source_manifest_sha256": _sha(source_path),
            "wave1_manifest_sha256": _sha(primary_path),
            "wave1_retrieval_audit_sha256": _sha(wave1_audit_path),
            "historical_exclusion_manifest_sha256": exclusion_hashes,
            "reserve_manifest_sha256": hashlib.sha256(
                content
            ).hexdigest(),
            "used_for_tuning": False,
            "claim_boundary": config["claim_boundary"],
        }
    )
    output = ROOT / config["reserve_manifest"]
    audit_path = ROOT / config["reserve_freeze_audit"]
    _write_frozen(output, content)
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
