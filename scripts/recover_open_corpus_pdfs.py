from __future__ import annotations

import argparse
import csv
import json
import time
from collections import Counter
from pathlib import Path

from solid_waste_lci_agent.oa_fulltext import (
    retrieve_open_pdf,
    safe_pdf_name,
)


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Recover OpenAlex-open full texts through direct PDF locations "
            "publisher-hosted open fallbacks and PubMed Central OA packages, "
            "with byte-level validation."
        )
    )
    parser.add_argument(
        "--queue",
        default="data/corpus/discovery/cementitious_v1/open_pdf_queue.csv",
    )
    parser.add_argument(
        "--output-dir",
        default="data/corpus/fulltext/cementitious_v1/open",
    )
    parser.add_argument(
        "--manifest",
        default=(
            "data/corpus/discovery/cementitious_v1/"
            "open_pdf_recovery_manifest.csv"
        ),
    )
    parser.add_argument(
        "--summary",
        default=(
            "data/corpus/discovery/cementitious_v1/"
            "open_pdf_recovery_audit.json"
        ),
    )
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--delay", type=float, default=0.15)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    queue_path = (ROOT / args.queue).resolve()
    output_dir = (ROOT / args.output_dir).resolve()
    manifest_path = (ROOT / args.manifest).resolve()
    summary_path = (ROOT / args.summary).resolve()
    rows = list(csv.DictReader(queue_path.open(encoding="utf-8-sig")))
    if args.limit > 0:
        rows = rows[: args.limit]
    results = []
    for index, row in enumerate(rows, start=1):
        destination = output_dir / safe_pdf_name(row["paper_id"])
        result = retrieve_open_pdf(
            paper_id=row["paper_id"],
            doi=row["doi"],
            primary_pdf_url=row["pdf_url"],
            destination=destination,
        )
        results.append(
            {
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
        )
        print(
            f"[{index}/{len(rows)}] {row['paper_id']}: "
            f"{result['download_verification']} "
            f"({result['retrieval_method'] or 'none'})",
            flush=True,
        )
        if args.delay:
            time.sleep(args.delay)

    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(results[0]))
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
        "interpretation": (
            "Retrieval exhausted is not evidence of paywall or full-text "
            "absence. Open metadata, HTTP retrieval and byte verification "
            "remain separate states."
        ),
    }
    summary_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
