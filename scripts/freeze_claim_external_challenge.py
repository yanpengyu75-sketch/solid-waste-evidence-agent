from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from typing import Any
import zipfile

from solid_waste_lci_agent.evidence_readiness import ReportedOutcome
from solid_waste_lci_agent.ingest import ingest_document, verify_quote


ROOT = Path(__file__).resolve().parents[1]
DOI_PATTERN = re.compile(
    r"10\.[0-9]{4,9}/[-._;()/:A-Z0-9]+",
    re.IGNORECASE,
)
FROZEN_CORE_FILES = (
    "src/solid_waste_lci_agent/claim_agent.py",
    "src/solid_waste_lci_agent/ingest.py",
    "src/solid_waste_lci_agent/evidence_readiness.py",
    "src/solid_waste_lci_agent/claim_validation.py",
    "scripts/run_claim_readiness_agent.py",
    "configs/evidence_readiness_contract_v1.json",
    "configs/non_predictive_validation_protocol_v1.json",
)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalise_doi(value: str) -> str:
    value = value.casefold().strip().rstrip(".,;:)]}'\"")
    value = re.sub(r"\.pdf$", "", value)
    return value.rstrip(".,;:)]}'\"")


def baseline_dois(commit: str) -> set[str]:
    process = subprocess.run(
        [
            "git",
            "grep",
            "-I",
            "-h",
            "-E",
            r"10\.[0-9]{4,9}/[-._;()/:[:alnum:]]+",
            commit,
            "--",
            "configs",
            "data/corpus",
            "results",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )
    if process.returncode not in {0, 1}:
        raise RuntimeError(process.stderr.strip())
    return {
        normalise_doi(value)
        for value in DOI_PATTERN.findall(process.stdout)
    }


def _git_blob(commit: str, path: str) -> str:
    return subprocess.check_output(
        ["git", "rev-parse", f"{commit}:{path}"],
        cwd=ROOT,
        text=True,
    ).strip()


def _current_blob(path: str) -> str:
    return subprocess.check_output(
        ["git", "hash-object", path],
        cwd=ROOT,
        text=True,
    ).strip()


def build_freeze_audit(config_path: Path) -> dict[str, Any]:
    config = read_json(config_path)
    baseline = config["baseline_core_commit"]
    prior_dois = baseline_dois(baseline)
    core_rows = []
    for path in FROZEN_CORE_FILES:
        baseline_blob = _git_blob(baseline, path)
        current_blob = _current_blob(path)
        core_rows.append(
            {
                "path": path,
                "baseline_blob": baseline_blob,
                "current_blob": current_blob,
                "matches_baseline": baseline_blob == current_blob,
            }
        )

    paper_rows = []
    anchor_rows = []
    for paper in config["papers"]:
        source = ROOT / paper["source_path"]
        source_bytes = source.read_bytes()
        source_hash_match = sha256_file(source) == paper["source_sha256"]
        verified_pdf = source_bytes.startswith(b"%PDF")
        supporting_rows = []
        for item in paper["supporting_files"]:
            path = ROOT / item["path"]
            valid_container = (
                path.read_bytes().startswith(b"%PDF")
                if path.suffix.casefold() == ".pdf"
                else zipfile.is_zipfile(path)
            )
            supporting_rows.append(
                {
                    "path": item["path"],
                    "hash_match": sha256_file(path) == item["sha256"],
                    "valid_container": valid_container,
                }
            )

        anchor_path = ROOT / paper["anchor_path"]
        anchor = read_json(anchor_path)
        question_matches = (
            anchor.get("scientific_question")
            == paper.get("scientific_question")
        )
        reference = ReportedOutcome.model_validate(
            anchor["reference_outcome"]
        )
        document = ingest_document(source)
        quote_verified, quote_note = verify_quote(
            document,
            page=reference.evidence.page,
            quote=reference.evidence.quote,
        )
        anchor_rows.append(
            {
                "paper_id": paper["paper_id"],
                "anchor_id": anchor["anchor_id"],
                "anchor_sha256": sha256_file(anchor_path),
                "quote_verified": quote_verified,
                "quote_verification_note": quote_note,
                "reference_kind": reference.kind,
                "scientific_question_matches_config": question_matches,
            }
        )
        paper_rows.append(
            {
                "paper_id": paper["paper_id"],
                "doi": paper["doi"],
                "doi_absent_from_baseline_corpus": (
                    normalise_doi(paper["doi"]) not in prior_dois
                ),
                "process_family": paper["process_family"],
                "lead_author_group": paper["lead_author_group"],
                "source_hash_match": source_hash_match,
                "verified_pdf": verified_pdf,
                "supporting_files": supporting_rows,
            }
        )

    doi_values = [normalise_doi(row["doi"]) for row in paper_rows]
    author_groups = [row["lead_author_group"] for row in paper_rows]
    all_supporting_valid = all(
        item["hash_match"] and item["valid_container"]
        for row in paper_rows
        for item in row["supporting_files"]
    )
    evaluation_file_rows = [
        {
            "path": path,
            "sha256": sha256_file(ROOT / path),
        }
        for path in config.get("frozen_evaluation_files", [])
    ]
    all_checks_pass = all(
        [
            all(row["matches_baseline"] for row in core_rows),
            len(doi_values) == len(set(doi_values)),
            all(
                row["doi_absent_from_baseline_corpus"]
                for row in paper_rows
            ),
            len(author_groups) == len(set(author_groups)),
            all(
                row["source_hash_match"] and row["verified_pdf"]
                for row in paper_rows
            ),
            all_supporting_valid,
            all(row["quote_verified"] for row in anchor_rows),
            all(
                row["scientific_question_matches_config"]
                for row in anchor_rows
            ),
        ]
    )
    return {
        "evaluation_id": config["evaluation_id"],
        "generated_at": "2026-07-16",
        "baseline_core_commit": baseline,
        "used_for_tuning": config["used_for_tuning"],
        "formal_performance_claim_allowed": False,
        "paper_count": len(paper_rows),
        "process_family_count": len(
            {row["process_family"] for row in paper_rows}
        ),
        "all_frozen_core_files_match_baseline": all(
            row["matches_baseline"] for row in core_rows
        ),
        "all_dois_absent_from_baseline_corpus": all(
            row["doi_absent_from_baseline_corpus"]
            for row in paper_rows
        ),
        "all_source_hashes_and_containers_valid": all(
            row["source_hash_match"] and row["verified_pdf"]
            for row in paper_rows
        )
        and all_supporting_valid,
        "all_anchor_quotes_verified_before_agent_run": all(
            row["quote_verified"] for row in anchor_rows
        ),
        "all_scientific_questions_match_frozen_anchors": all(
            row["scientific_question_matches_config"]
            for row in anchor_rows
        ),
        "all_checks_pass": all_checks_pass,
        "core_files": core_rows,
        "frozen_evaluation_files": evaluation_file_rows,
        "papers": paper_rows,
        "anchors": anchor_rows,
        "runtime_isolation": config["runtime_isolation"],
        "claim_boundary": config["claim_boundary"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Freeze a common-claim external challenge and verify that its "
            "papers were absent from the baseline corpus."
        )
    )
    parser.add_argument(
        "--config",
        default="configs/evidence_readiness_external_challenge_v1.json",
    )
    parser.add_argument(
        "--output",
        default=(
            "data/corpus/formal_anchors/"
            "evidence_readiness_external_challenge_v1/freeze_audit.json"
        ),
    )
    args = parser.parse_args()
    audit = build_freeze_audit(ROOT / args.config)
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if audit["all_checks_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
