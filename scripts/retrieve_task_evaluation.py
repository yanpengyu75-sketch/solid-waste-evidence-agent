from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import urllib.error
import urllib.request

from solid_waste_lci_agent.ingest import ingest_document


ROOT = Path(__file__).resolve().parents[1]


def resolve(path: str) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else ROOT / candidate


def sha256_bytes(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def retrieve(url: str) -> tuple[str, bytes, str, str]:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 solid-waste-task-evaluation-retriever/1.0"
            )
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            content = response.read()
            content_type = str(response.headers.get("Content-Type") or "")
            effective_url = response.geturl()
    except urllib.error.HTTPError as exc:
        return (
            "blocked_http",
            b"",
            "",
            f"HTTP {exc.code}: {exc.reason}",
        )
    except Exception as exc:
        return (
            "download_failed",
            b"",
            "",
            f"{type(exc).__name__}: {exc}",
        )
    if not content.startswith(b"%PDF"):
        return (
            "non_pdf_response",
            b"",
            effective_url,
            f"content_type={content_type}; bytes={len(content)}",
        )
    if len(content) < 20_000:
        return (
            "invalid_pdf_too_small",
            b"",
            effective_url,
            f"bytes={len(content)}",
        )
    return "verified_pdf", content, effective_url, ""


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Retrieve a previously frozen task evaluation set. This script "
            "does not modify the frozen evaluation manifest."
        )
    )
    parser.add_argument("--config", required=True)
    args = parser.parse_args()

    config = json.loads(
        resolve(args.config).read_text(encoding="utf-8")
    )
    discovery_dir = resolve(config["output_dir"])
    frozen_manifest_path = discovery_dir / "evaluation_manifest.csv"
    frozen_manifest_hash_before = hashlib.sha256(
        frozen_manifest_path.read_bytes()
    ).hexdigest()
    with frozen_manifest_path.open(
        encoding="utf-8", newline=""
    ) as handle:
        frozen_rows = list(csv.DictReader(handle))

    fulltext_dir = (
        ROOT
        / "data/corpus/fulltext/open_world_tasks"
        / config["evaluation_id"]
        / "frozen_evaluation"
    )
    rows = []
    for row in frozen_rows:
        paper_id = row["paper_id"]
        path = fulltext_dir / f"{paper_id.replace('/', '_')}.pdf"
        status, content, effective_url, error = retrieve(
            row["retrieval_url"]
        )
        page_count = 0
        if status == "verified_pdf":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            page_count = len(ingest_document(path).pages)
        rows.append(
            {
                "evaluation_id": config["evaluation_id"],
                "paper_id": paper_id,
                "doi": row["doi"],
                "title": row["title"],
                "journal": row["journal"],
                "role": row["role"],
                "used_for_tuning": row["used_for_tuning"],
                "requested_url": row["retrieval_url"],
                "effective_url": effective_url,
                "download_verification": status,
                "source_path": (
                    str(path.relative_to(ROOT)) if path.exists() else ""
                ),
                "sha256": (
                    sha256_bytes(content)
                    if status == "verified_pdf"
                    else ""
                ),
                "bytes": len(content),
                "page_count": page_count,
                "read_status": "not_read",
                "agent_run_status": "not_run",
                "error": error,
            }
        )

    retrieval_manifest_path = discovery_dir / "retrieval_manifest.csv"
    with retrieval_manifest_path.open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    frozen_manifest_hash_after = hashlib.sha256(
        frozen_manifest_path.read_bytes()
    ).hexdigest()
    statuses = sorted({row["download_verification"] for row in rows})
    audit = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "evaluation_id": config["evaluation_id"],
        "paper_count": len(rows),
        "verified_pdf_count": sum(
            row["download_verification"] == "verified_pdf"
            for row in rows
        ),
        "status_counts": {
            status: sum(
                row["download_verification"] == status for row in rows
            )
            for status in statuses
        },
        "frozen_manifest_hash_before": frozen_manifest_hash_before,
        "frozen_manifest_hash_after": frozen_manifest_hash_after,
        "frozen_manifest_unchanged": (
            frozen_manifest_hash_before == frozen_manifest_hash_after
        ),
        "used_for_tuning": False,
        "retrieval_does_not_authorize_schema_changes": True,
    }
    (discovery_dir / "retrieval_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
