from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]


def canonical_json(value: object) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def sha256_json(value: object) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def resolve(path: str) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else ROOT / candidate


def normalized_doi(value: str) -> str:
    return value.strip().casefold().removeprefix("https://doi.org/")


def author_set(value: str | None) -> set[str]:
    return {
        item.strip().casefold()
        for item in str(value or "").split("|")
        if item.strip()
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Freeze a metadata-selected task evaluation set before full-text "
            "retrieval or Agent execution."
        )
    )
    parser.add_argument("--config", required=True)
    args = parser.parse_args()

    config_path = resolve(args.config)
    config = read_json(config_path)
    metadata_path = resolve(config["candidate_metadata_path"])
    pilot_path = resolve(config["development_pilot_config_path"])
    compiled_path = resolve(config["pilot_compiled_task_path"])
    output_dir = resolve(config["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)

    with metadata_path.open(encoding="utf-8", newline="") as handle:
        metadata_rows = list(csv.DictReader(handle))
    metadata_by_doi = {
        normalized_doi(row["doi"]): row
        for row in metadata_rows
        if row.get("doi")
    }
    pilot = read_json(pilot_path)
    compiled = read_json(compiled_path)
    development_dois = {
        normalized_doi(item["doi"]) for item in pilot["papers"]
    }
    development_authors: set[str] = set()
    for doi in development_dois:
        row = metadata_by_doi.get(doi)
        if row is not None:
            development_authors.update(
                author_set(row.get("author_group_seed"))
            )
    prior_evaluation_dois: set[str] = set()
    for manifest_value in config.get(
        "excluded_evaluation_manifest_paths", []
    ):
        with resolve(manifest_value).open(
            encoding="utf-8", newline=""
        ) as handle:
            prior_evaluation_dois.update(
                normalized_doi(row["doi"])
                for row in csv.DictReader(handle)
                if row.get("doi")
            )

    manifest_rows: list[dict[str, Any]] = []
    selected_dois: set[str] = set()
    errors: list[str] = []
    author_overlaps: dict[str, list[str]] = {}
    for position, selected in enumerate(
        config["selected_papers"], start=1
    ):
        doi = normalized_doi(selected["doi"])
        if doi in selected_dois:
            errors.append(f"duplicate selected DOI: {doi}")
            continue
        selected_dois.add(doi)
        if doi in development_dois:
            errors.append(f"development DOI selected for evaluation: {doi}")
        if doi in prior_evaluation_dois:
            errors.append(
                f"prior evaluation DOI selected again: {doi}"
            )
        metadata = metadata_by_doi.get(doi)
        if metadata is None:
            errors.append(f"selected DOI missing from candidate metadata: {doi}")
            continue
        overlap = sorted(
            author_set(metadata.get("author_group_seed"))
            .intersection(development_authors)
        )
        if overlap:
            author_overlaps[doi] = overlap
            errors.append(
                f"author-group overlap with development set: {doi}"
            )
        manifest_rows.append(
            {
                "evaluation_id": config["evaluation_id"],
                "selection_order": position,
                "paper_id": metadata["paper_id"],
                "doi": doi,
                "title": metadata["title"],
                "journal": metadata["journal"],
                "publication_date": metadata["publication_date"],
                "author_group_seed": metadata.get(
                    "author_group_seed", ""
                ),
                "metadata_candidate_status": metadata[
                    "candidate_status"
                ],
                "role": config["role"],
                "used_for_tuning": config["used_for_tuning"],
                "eligible_for_task_specific_external_evaluation": config[
                    "eligible_for_task_specific_external_evaluation"
                ],
                "eligible_for_open_world_cross_task_claim": config[
                    "eligible_for_open_world_cross_task_claim"
                ],
                "retrieval_url": selected["retrieval_url"],
                "access_classification": selected[
                    "access_classification"
                ],
                "retrieval_status": selected["retrieval_status"],
                "read_status": "not_read",
                "agent_run_status": "not_run",
            }
        )

    if errors:
        raise SystemExit("\n".join(errors))

    manifest_path = output_dir / "evaluation_manifest.csv"
    with manifest_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=list(manifest_rows[0]),
        )
        writer.writeheader()
        writer.writerows(manifest_rows)

    evaluation_compiled = dict(compiled)
    evaluation_compiled["formal_freeze_status"] = "frozen_for_evaluation"
    frozen_compiled_path = output_dir / "compiled_task_evaluation_frozen.json"
    frozen_compiled_path.write_text(
        json.dumps(evaluation_compiled, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    freeze_audit = {
        "evaluation_id": config["evaluation_id"],
        "frozen_at": config["frozen_at"],
        "selection_stage": config["selection_stage"],
        "selected_paper_count": len(manifest_rows),
        "development_paper_count": len(development_dois),
        "doi_overlap_with_development": [],
        "doi_overlap_with_prior_evaluations": [],
        "author_overlap_with_development": author_overlaps,
        "fulltexts_read_before_freeze": 0,
        "agent_runs_before_freeze": 0,
        "used_for_tuning": config["used_for_tuning"],
        "allows_core_changes_after_run": config[
            "allows_core_changes_after_run"
        ],
        "allows_schema_changes_after_run": config[
            "allows_schema_changes_after_run"
        ],
        "claim_scope": config["claim_scope"],
        "task_spec_hash": compiled["task_spec_hash"],
        "schema_hash": compiled["schema_hash"],
        "pilot_formal_freeze_status": compiled["formal_freeze_status"],
        "evaluation_formal_freeze_status": evaluation_compiled[
            "formal_freeze_status"
        ],
        "config_hash": sha256_json(config),
        "manifest_hash": hashlib.sha256(
            manifest_path.read_bytes()
        ).hexdigest(),
        "frozen_compiled_task_hash": hashlib.sha256(
            frozen_compiled_path.read_bytes()
        ).hexdigest(),
        "freeze_valid": True,
    }
    audit_path = output_dir / "freeze_audit.json"
    audit_path.write_text(
        json.dumps(freeze_audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(freeze_audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
