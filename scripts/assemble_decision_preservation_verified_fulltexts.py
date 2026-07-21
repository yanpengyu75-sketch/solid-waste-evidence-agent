from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.ingest import ingest_document
from solid_waste_lci_agent.oa_fulltext import validate_pdf_bytes


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_preservation_fulltext_v1.json"


FIELDS = [
    "verified_rank",
    "retrieval_wave",
    "paper_id",
    "doi",
    "title",
    "process_family",
    "source_path",
    "source_sha256",
    "bytes",
    "page_count",
    "character_count",
    "parse_status",
    "scanned_pdf_suspected",
    "used_for_tuning",
    "eligible_for_decision_anchor_check",
    "eligible_for_agent_input",
    "read_status",
]


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assemble_verified_rows(
    waves: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[str]]:
    rows = []
    errors = []
    seen_ids: set[str] = set()
    seen_dois: set[str] = set()
    seen_hashes: set[str] = set()
    for wave in waves:
        queue_path = ROOT / wave["queue"]
        retrieval_path = ROOT / wave["retrieval_manifest"]
        with queue_path.open(
            encoding="utf-8-sig",
            newline="",
        ) as stream:
            queue = {
                row["paper_id"]: row for row in csv.DictReader(stream)
            }
        with retrieval_path.open(
            encoding="utf-8-sig",
            newline="",
        ) as stream:
            retrieval_rows = list(csv.DictReader(stream))
        for retrieval in retrieval_rows:
            if retrieval["download_verification"] != "verified_pdf":
                continue
            paper_id = retrieval["paper_id"]
            metadata = queue.get(paper_id)
            if metadata is None:
                errors.append(f"retrieval_not_in_queue:{paper_id}")
                continue
            source_path = ROOT / retrieval["local_path"]
            if not source_path.exists():
                errors.append(f"source_missing:{paper_id}")
                continue
            content = source_path.read_bytes()
            valid, reason = validate_pdf_bytes(content)
            if not valid:
                errors.append(f"invalid_pdf:{paper_id}:{reason}")
                continue
            observed_hash = hashlib.sha256(content).hexdigest()
            if observed_hash != retrieval["sha256"]:
                errors.append(f"source_hash_mismatch:{paper_id}")
                continue
            doi = retrieval["doi"].strip().casefold()
            if paper_id in seen_ids:
                errors.append(f"duplicate_paper_id:{paper_id}")
                continue
            if doi in seen_dois:
                errors.append(f"duplicate_doi:{doi}")
                continue
            if observed_hash in seen_hashes:
                errors.append(f"duplicate_source_hash:{paper_id}")
                continue
            seen_ids.add(paper_id)
            seen_dois.add(doi)
            seen_hashes.add(observed_hash)
            document = ingest_document(source_path)
            rows.append(
                {
                    "verified_rank": len(rows) + 1,
                    "retrieval_wave": wave["wave_id"],
                    "paper_id": paper_id,
                    "doi": doi,
                    "title": retrieval["title"],
                    "process_family": metadata["process_family"],
                    "source_path": str(source_path.relative_to(ROOT)),
                    "source_sha256": observed_hash,
                    "bytes": len(content),
                    "page_count": len(document.pages),
                    "character_count": document.char_count,
                    "parse_status": "parsed",
                    "scanned_pdf_suspected": (
                        document.scanned_pdf_suspected
                    ),
                    "used_for_tuning": False,
                    "eligible_for_decision_anchor_check": True,
                    "eligible_for_agent_input": False,
                    "read_status": "machine_parsed_not_human_read",
                }
            )
    return rows, errors


def main() -> int:
    config = _json(CONFIG)
    rows, errors = assemble_verified_rows(config["retrieval_waves"])
    output = ROOT / config["verified_manifest"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    wave_audits = {
        wave["wave_id"]: {
            "retrieval_audit": wave["retrieval_audit"],
            "retrieval_audit_sha256": _sha(
                ROOT / wave["retrieval_audit"]
            ),
            **_json(ROOT / wave["retrieval_audit"]),
        }
        for wave in config["retrieval_waves"]
    }
    family_counts = Counter(row["process_family"] for row in rows)
    audit = {
        "audit_id": "decision_preservation_fulltext_verification_v1",
        "generated_at": config["designed_at"],
        "verified_fulltext_count": len(rows),
        "target_evaluable_decision_items": config[
            "target_evaluable_decision_items"
        ],
        "verified_fulltexts_exceed_target": (
            len(rows) >= int(config["target_evaluable_decision_items"])
        ),
        "retrieval_wave_counts": dict(
            sorted(Counter(row["retrieval_wave"] for row in rows).items())
        ),
        "process_family_counts": dict(sorted(family_counts.items())),
        "scanned_pdf_suspected_count": sum(
            row["scanned_pdf_suspected"] is True for row in rows
        ),
        "all_sources_parsed": all(
            row["parse_status"] == "parsed" for row in rows
        ),
        "all_not_used_for_tuning": all(
            row["used_for_tuning"] is False for row in rows
        ),
        "all_not_yet_agent_inputs": all(
            row["eligible_for_agent_input"] is False for row in rows
        ),
        "retrieval_waves": wave_audits,
        "verified_manifest": config["verified_manifest"],
        "verified_manifest_sha256": _sha(output),
        "error_count": len(errors),
        "errors": errors,
        "verification_valid": (
            not errors
            and len(rows) >= int(
                config["target_evaluable_decision_items"]
            )
            and all(row["parse_status"] == "parsed" for row in rows)
        ),
        "claim_boundary": config["claim_boundary"],
    }
    audit_path = ROOT / config["verification_audit"]
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if audit["verification_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
