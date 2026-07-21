from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from solid_waste_lci_agent.oa_fulltext import (
    retrieve_open_pdf,
    safe_pdf_name,
)


ROOT = Path(__file__).resolve().parents[1]
QUEUE = ROOT / (
    "data/corpus/discovery/cementitious_v3_checkpoint/open_pdf_queue.csv"
)
OUTPUT_DIR = ROOT / "data/corpus/fulltext/cementitious_v3_checkpoint/open"
MANIFEST = ROOT / (
    "data/corpus/discovery/cementitious_v3_checkpoint/"
    "open_pdf_recovery_manifest.csv"
)
SUMMARY = ROOT / (
    "data/corpus/discovery/cementitious_v3_checkpoint/"
    "open_pdf_recovery_audit.json"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=3)
    return parser.parse_args()


def _recover(index: int, row: dict[str, str]) -> tuple[int, dict]:
    destination = OUTPUT_DIR / safe_pdf_name(row["paper_id"])
    result = retrieve_open_pdf(
        paper_id=row["paper_id"],
        doi=row["doi"],
        primary_pdf_url=row["pdf_url"],
        destination=destination,
    )
    return index, {
        "paper_id": row["paper_id"],
        "doi": row["doi"],
        "title": row["title"],
        "oa_metadata_claim": "open",
        "status": result["status"],
        "download_verification": result["download_verification"],
        "retrieval_method": result["retrieval_method"],
        "resolved_url": result["resolved_url"],
        "local_path": (
            str(destination.relative_to(ROOT))
            if destination.exists()
            else ""
        ),
        "bytes": result["bytes"],
        "sha256": result["sha256"],
        "error": result["error"],
        "attempt_log": json.dumps(
            result["attempt_log"],
            ensure_ascii=False,
        ),
        "access_classification": "not_assessed_as_paywall",
        "read_status": "not_read",
    }


def main() -> int:
    args = parse_args()
    rows = list(csv.DictReader(QUEUE.open(encoding="utf-8-sig")))
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    indexed_results: dict[int, dict] = {}
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(_recover, index, row): (index, row)
            for index, row in enumerate(rows, start=1)
        }
        for completed, future in enumerate(
            as_completed(futures),
            start=1,
        ):
            index, result = future.result()
            indexed_results[index] = result
            print(
                f"[{completed}/{len(rows)}] {result['paper_id']}: "
                f"{result['download_verification']} "
                f"({result['retrieval_method'] or 'none'})",
                flush=True,
            )
    results = [indexed_results[index] for index in sorted(indexed_results)]
    with MANIFEST.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(results[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(results)
    counts = Counter(row["download_verification"] for row in results)
    methods = Counter(
        row["retrieval_method"] or "none"
        for row in results
        if row["download_verification"] == "verified_pdf"
    )
    audit = {
        "attempted": len(results),
        "verified_pdf": counts.get("verified_pdf", 0),
        "verification_counts": dict(sorted(counts.items())),
        "verified_retrieval_methods": dict(sorted(methods.items())),
        "workers": args.workers,
        "interpretation": (
            "Retrieval exhausted is not evidence of paywall or full-text "
            "absence. Open metadata, HTTP retrieval and byte verification "
            "remain separate states."
        ),
    }
    SUMMARY.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
