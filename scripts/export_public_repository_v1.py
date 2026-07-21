from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
MAX_PUBLIC_FILE_BYTES = 95 * 1024 * 1024

ROOT_FILES = {
    ".gitignore",
    ".zenodo.json",
    "CITATION.cff",
    "LICENSE",
    "Makefile",
    "README.md",
    "pyproject.toml",
    "requirements-lock.txt",
    "requirements.txt",
    "start_chat.command",
}

CODE_PREFIXES = (
    "app/",
    "configs/",
    "docs/",
    "scripts/",
    "src/",
    "tests/",
    "tools/",
)

DATA_FILES = {
    "data/corpus/discovery/evidence_readiness_v3/candidate_manifest.csv",
    "data/corpus/evidence_readiness_v3/formal_agent_input_manifest.csv",
    "data/corpus/evidence_readiness_v3/formal_verified_manifest.csv",
}

DECISION_FILES = {
    "results/decision_preservation_v1/"
    "decision_question_packet_final20_audit_v2.json",
    "results/decision_preservation_v1/"
    "decision_method_batch_audit_v2_final20.json",
    "results/decision_preservation_v1/"
    "decision_machine_provisional_evaluation_v2_final20.json",
}

FORBIDDEN_PREFIXES = (
    "data/raw/",
    "data/corpus/fulltext/",
    "data/background_databases/",
    "results/chat_sessions/",
    "outputs/formal_reference_v1/",
    "reports/",
    "tmp/",
)

OUTPUT_PREFIXES = (
    "outputs/paper_results_v1/",
    "outputs/supplementary_information_v1/",
    "outputs/release_audit_v1/",
)

OUTPUT_EXCLUDED_PARTS = {
    "_docx_qa",
    "_xlsx_qa",
}

SECRET_PATTERNS = {
    "OpenAI-style API key": re.compile(rb"\bsk-[A-Za-z0-9_-]{20,}\b"),
    "GitHub classic token": re.compile(rb"\bghp_[A-Za-z0-9]{20,}\b"),
    "GitHub fine-grained token": re.compile(
        rb"\bgithub_pat_[A-Za-z0-9_]{20,}\b"
    ),
    "private home path": re.compile(rb"/Users/" + b"yanpengyu"),
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Export a clean public repository from a committed Git ref. "
            "Licensed databases, source PDFs, local paths and old Git history "
            "are excluded."
        )
    )
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="Destination directory for the clean public repository.",
    )
    parser.add_argument(
        "--source-ref",
        default="HEAD",
        help="Committed Git ref to export (default: HEAD).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Remove an existing output directory before export.",
    )
    parser.add_argument(
        "--source-only",
        action="store_true",
        help=(
            "Export only source code, configurations, tests and package "
            "metadata. Do not export data, results, manuscript files, "
            "supplementary files or a release manifest."
        ),
    )
    return parser.parse_args()


def run_git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], cwd=ROOT)


def tracked_paths(source_ref: str) -> list[str]:
    payload = run_git(
        "ls-tree",
        "-r",
        "-z",
        "--name-only",
        source_ref,
    )
    return sorted(
        value.decode("utf-8", "surrogateescape")
        for value in payload.split(b"\0")
        if value
    )


def is_public_output(path: str) -> bool:
    if not path.startswith(OUTPUT_PREFIXES):
        return False
    parts = PurePosixPath(path).parts
    if any(part in OUTPUT_EXCLUDED_PARTS for part in parts):
        return False
    if path.endswith(".inspect.ndjson"):
        return False
    if path.lower().endswith((".tif", ".tiff")):
        return False
    return True


def is_public_result(path: str) -> bool:
    evidence_prefix = "results/evidence_readiness_v3/"
    if path.startswith(evidence_prefix):
        remainder = path.removeprefix(evidence_prefix)
        if "/" not in remainder and path.endswith(".json"):
            return True
        if remainder.startswith("formal_agent_runs/"):
            return not remainder.endswith("/document.json")
    return path in DECISION_FILES


def is_public_path(path: str, *, source_only: bool = False) -> bool:
    if path in ROOT_FILES or path in DATA_FILES:
        if source_only and path in DATA_FILES:
            return False
        return True
    if path.startswith(CODE_PREFIXES):
        if source_only and path.startswith("docs/"):
            return False
        return True
    if source_only:
        return False
    if is_public_result(path) or is_public_output(path):
        return True
    return False


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def audit_payload(path: str, payload: bytes) -> list[str]:
    issues: list[str] = []
    if len(payload) > MAX_PUBLIC_FILE_BYTES:
        issues.append(
            f"{path}: {len(payload)} bytes exceeds the 95 MiB public limit"
        )
    if path.startswith(FORBIDDEN_PREFIXES):
        issues.append(f"{path}: forbidden release path")
    lowered = path.lower()
    if "ecoinvent" in lowered and not path.startswith(
        ("scripts/", "src/", "tests/", "docs/")
    ):
        issues.append(f"{path}: licensed ecoinvent-derived path is forbidden")
    if lowered.endswith(".pdf") and not path.startswith(
        "outputs/paper_results_v1/figures/"
    ):
        issues.append(f"{path}: source or non-figure PDF is forbidden")
    for label, pattern in SECRET_PATTERNS.items():
        if pattern.search(payload):
            issues.append(f"{path}: contains {label}")
    return issues


def prepare_output(output: Path, *, force: bool) -> Path:
    destination = output.expanduser().resolve()
    if destination == ROOT or ROOT in destination.parents:
        raise SystemExit("The public export must be outside the source repository.")
    if destination.exists():
        if not force:
            raise SystemExit(
                f"Output exists: {destination}. Use --force to replace it."
            )
        shutil.rmtree(destination)
    destination.mkdir(parents=True)
    return destination


def export_repository(
    *,
    source_ref: str,
    output: Path,
    force: bool,
    source_only: bool,
) -> dict[str, object]:
    destination = prepare_output(output, force=force)
    source_commit = run_git("rev-parse", source_ref).decode().strip()
    selected = [
        path
        for path in tracked_paths(source_ref)
        if is_public_path(path, source_only=source_only)
    ]
    if not selected:
        raise SystemExit("Public allowlist selected no tracked files.")

    issues: list[str] = []
    entries: list[dict[str, object]] = []
    for path in selected:
        payload = run_git("show", f"{source_ref}:{path}")
        issues.extend(audit_payload(path, payload))
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(payload)
        entries.append(
            {
                "relative_path": path,
                "bytes": len(payload),
                "sha256": sha256_bytes(payload),
            }
        )

    if issues:
        shutil.rmtree(destination)
        raise SystemExit(
            "Public release audit failed:\n- " + "\n- ".join(sorted(issues))
        )

    manifest = {
        "release_id": (
            "solid_waste_evidence_agent_source_only_v1"
            if source_only
            else "solid_waste_evidence_agent_public_v1"
        ),
        "generated_at": date.today().isoformat(),
        "source_ref": source_ref,
        "source_commit": source_commit,
        "file_count": len(entries),
        "total_bytes": sum(int(entry["bytes"]) for entry in entries),
        "excluded_content": [
            "source-paper PDFs and parsed full text",
            "ecoinvent and other licensed databases",
            "human working workbooks and chat/session artifacts",
            "QA previews, TIFF submission copies and local absolute paths",
            "the source repository Git history",
        ],
        "files": entries,
    }
    if not source_only:
        manifest_path = destination / "public_release_manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    post_issues: list[str] = []
    for path in destination.rglob("*"):
        if not path.is_file():
            continue
        relative = path.relative_to(destination).as_posix()
        post_issues.extend(audit_payload(relative, path.read_bytes()))
    if post_issues:
        shutil.rmtree(destination)
        raise SystemExit(
            "Post-export audit failed:\n- "
            + "\n- ".join(sorted(post_issues))
        )

    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return manifest


def main() -> int:
    args = parse_args()
    export_repository(
        source_ref=args.source_ref,
        output=args.output,
        force=args.force,
        source_only=args.source_only,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
