from __future__ import annotations

import argparse
import csv
import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from solid_waste_lci_agent.ingest import ingest_document


ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def retrieve(url: str, output: Path) -> tuple[str, str]:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 solid-waste-task-pilot/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            content = response.read()
    except Exception as exc:
        return "download_failed", f"{type(exc).__name__}: {exc}"
    if not content.startswith(b"%PDF"):
        return "non_pdf_response", (
            f"response does not start with %PDF; bytes={len(content)}"
        )
    if len(content) < 20_000:
        return "invalid_pdf_too_small", f"bytes={len(content)}"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(content)
    return "verified_pdf", ""


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Retrieve and hash a development-only task pilot."
    )
    parser.add_argument("--config", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    config = json.loads((ROOT / args.config).read_text(encoding="utf-8"))
    output_dir = ROOT / args.output_dir
    rows = []
    for paper in config["papers"]:
        path = output_dir / f"{paper['paper_id']}.pdf"
        status, error = retrieve(paper["source_url"], path)
        row = {
            **paper,
            "pilot_id": config["pilot_id"],
            "role": config["role"],
            "used_for_tuning": config["used_for_tuning"],
            "eligible_for_formal_evaluation": config[
                "eligible_for_formal_evaluation"
            ],
            "download_status": status,
            "source_path": (
                str(path.relative_to(ROOT)) if path.exists() else ""
            ),
            "sha256": sha256(path) if path.exists() else "",
            "bytes": path.stat().st_size if path.exists() else 0,
            "page_count": (
                len(ingest_document(path).pages) if path.exists() else 0
            ),
            "error": error,
        }
        rows.append(row)
    manifest_path = (
        ROOT
        / "data/corpus/discovery/open_world_tasks"
        / config["pilot_id"]
        / "development_manifest.csv"
    )
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    with manifest_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    audit = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pilot_id": config["pilot_id"],
        "task_spec": config["task_spec"],
        "role": config["role"],
        "used_for_tuning": config["used_for_tuning"],
        "eligible_for_formal_evaluation": config[
            "eligible_for_formal_evaluation"
        ],
        "selection_note": config["selection_note"],
        "paper_count": len(rows),
        "verified_pdf_count": sum(
            row["download_status"] == "verified_pdf" for row in rows
        ),
        "status_counts": {
            status: sum(
                row["download_status"] == status for row in rows
            )
            for status in sorted(
                {row["download_status"] for row in rows}
            )
        },
        "formal_claim_allowed": False,
    }
    audit_path = manifest_path.with_name("retrieval_audit.json")
    audit_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
