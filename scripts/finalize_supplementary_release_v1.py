from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / "outputs" / "supplementary_information_v1"
JSON_OUTPUT = OUTPUT_DIR / "supplementary_release_manifest.json"
CSV_OUTPUT = OUTPUT_DIR / "supplementary_release_manifest.csv"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def git_head() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()


def build() -> None:
    excluded = {
        JSON_OUTPUT.name,
        CSV_OUTPUT.name,
        "Supplementary_Tables_v1.xlsx.inspect.ndjson",
    }
    files = []
    for path in sorted(OUTPUT_DIR.rglob("*")):
        if not path.is_file():
            continue
        if (
            any(
                part in {"_docx_qa", "_xlsx_qa"}
                for part in path.parts
            )
            or path.name in excluded
        ):
            continue
        files.append(
            {
                "relative_path": path.relative_to(OUTPUT_DIR).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "artifact_role": (
                    "supplementary_information"
                    if path.name == "Supplementary_Information_v1.docx"
                    else "supplementary_tables"
                    if path.name == "Supplementary_Tables_v1.xlsx"
                    else "machine_readable_support"
                ),
            }
        )
    payload = {
        "release_id": "solid_waste_evidence_readiness_supplement_v1",
        "generated_at": "2026-07-21",
        "repository_head_at_generation": git_head(),
        "file_count": len(files),
        "total_bytes": sum(row["bytes"] for row in files),
        "files": files,
        "excluded_from_release": [
            "source PDFs without redistribution permission",
            "ecoinvent and other licensed databases",
            "API credentials",
            "local render previews",
            "absolute workstation paths",
        ],
        "claim_boundary": (
            "This package supports the frozen execution and exploratory "
            "descriptive analyses. It does not establish confirmatory Agent "
            "superiority, universal solid-waste coverage, decision correctness "
            "or fully automated LCA."
        ),
    }
    JSON_OUTPUT.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    with CSV_OUTPUT.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=[
                "relative_path",
                "bytes",
                "sha256",
                "artifact_role",
            ],
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(files)
    print(JSON_OUTPUT)
    print(CSV_OUTPUT)


if __name__ == "__main__":
    build()
