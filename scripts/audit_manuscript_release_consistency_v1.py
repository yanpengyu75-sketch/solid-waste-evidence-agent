from __future__ import annotations

import csv
import json
import re
import tomllib
from pathlib import Path
from typing import Any

from docx import Document


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = (
    ROOT
    / "outputs"
    / "release_audit_v1"
    / "manuscript_si_code_consistency_audit.json"
)


def read_csv(relative: str) -> list[dict[str, str]]:
    with (ROOT / relative).open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        return list(csv.DictReader(stream))


def document_text(relative: str) -> str:
    document = Document(ROOT / relative)
    chunks = [paragraph.text for paragraph in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            chunks.extend(cell.text for cell in row.cells)
    return "\n".join(chunks)


def release_facing_text_files() -> list[Path]:
    public_export = (ROOT / "public_release_manifest.json").exists()
    explicit = [
        ROOT / "README.md",
        ROOT / "LICENSE",
        ROOT / "CITATION.cff",
        ROOT / ".zenodo.json",
        ROOT / "pyproject.toml",
        ROOT / "requirements.txt",
        ROOT / "requirements-lock.txt",
        ROOT / "docs" / "repository_release_and_archive_checklist_v1.md",
        ROOT / "scripts" / "build_paper_results_v1.py",
        ROOT / "scripts" / "build_full_empirical_manuscript_v1.py",
        ROOT / "scripts" / "build_supplementary_information_v1.py",
        ROOT / "scripts" / "finalize_supplementary_release_v1.py",
        ROOT / "scripts" / "reproduce_paper_release.py",
    ]
    if not public_export:
        explicit.extend(
            [
                ROOT / "data" / "background_databases" / "README.md",
                ROOT
                / "data"
                / "background_databases"
                / "background_process_index.csv",
            ]
        )
    recursive_roots = [
        ROOT / "outputs" / "paper_results_v1" / "source_data",
        ROOT
        / "outputs"
        / "supplementary_information_v1"
        / "supplementary_machine_readable",
    ]
    paths = list(explicit)
    for directory in recursive_roots:
        paths.extend(path for path in directory.rglob("*") if path.is_file())
    return sorted(set(paths))


def build_audit() -> dict[str, Any]:
    issues: list[str] = []
    reference_rows = {
        row["method_id"]: row
        for row in read_csv(
            "outputs/paper_results_v1/source_data/"
            "table2_exploratory_reference.csv"
        )
    }
    decision_rows = {
        row["method_id"]: row
        for row in read_csv(
            "outputs/paper_results_v1/source_data/"
            "table3_decision_diagnostics.csv"
        )
    }
    expected = {
        "agent": {"correct": 18, "n": 20, "unsafe": 2},
        "direct_llm": {"correct": 17, "n": 20, "unsafe": 4},
        "keyword_rule": {"correct": 7, "n": 20, "unsafe": 13},
    }
    for method, values in expected.items():
        row = reference_rows.get(method)
        if row is None:
            issues.append(f"missing_reference_method:{method}")
            continue
        observed = {
            "correct": int(row["primary_value_correct"]),
            "n": int(row["n"]),
            "unsafe": int(row["unsafe_answer_count"]),
        }
        if observed != values:
            issues.append(
                f"reference_metric_mismatch:{method}:{observed}:{values}"
            )

    agent_decision = decision_rows.get("agent")
    if agent_decision is None:
        issues.append("missing_decision_method:agent")
    elif (
        int(agent_decision["answered"]) != 13
        or int(agent_decision["needs_review"]) != 7
    ):
        issues.append("decision_metric_mismatch:agent")

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    manuscript = document_text(
        "outputs/paper_results_v1/full_empirical_manuscript_v1.docx"
    )
    supplement = document_text(
        "outputs/supplementary_information_v1/"
        "Supplementary_Information_v1.docx"
    )
    required_strings = {
        "README.md": [
            "Agent：18/20",
            "Direct LLM：17/20",
            "关键词规则：7/20",
            "Agent 2/20（10%）",
        ],
        "manuscript": [
            "18/20 for the Agent",
            "17/20 for a direct language-model baseline",
            "7/20 for keyword rules",
            "under the MIT License",
            "https://github.com/yanpengyu75-sketch/solid-waste-evidence-agent",
            "Pengyu Yan",
            "Heilongjiang University of Science and Technology",
            "yanpengyu75@gmail.com",
        ],
        "supplement": [
            "The formal Agent returned 37 claims",
            "none passed the reconstruction gate",
            "The Agent answered 13 of 20 decision questions",
            "Pengyu Yan",
            "Heilongjiang University of Science and Technology",
            "yanpengyu75@gmail.com",
        ],
    }
    text_by_name = {
        "README.md": readme,
        "manuscript": manuscript,
        "supplement": supplement,
    }
    for name, values in required_strings.items():
        for value in values:
            if value not in text_by_name[name]:
                issues.append(f"missing_release_text:{name}:{value}")

    forbidden_stale_metrics = [
        "Agent：15/18",
        "Direct LLM：14/18",
        "关键词规则：5/18",
    ]
    for value in forbidden_stale_metrics:
        if value in readme:
            issues.append(f"stale_readme_metric:{value}")

    package = tomllib.loads((ROOT / "pyproject.toml").read_text())
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    zenodo = json.loads((ROOT / ".zenodo.json").read_text(encoding="utf-8"))
    version = package["project"]["version"]
    if f"version: {version}" not in citation:
        issues.append("citation_version_mismatch")
    if zenodo.get("version") != version:
        issues.append("zenodo_version_mismatch")
    if package["project"].get("license") != "MIT":
        issues.append("pyproject_license_not_mit")

    absolute_path = re.compile(r"/Users/" + "yanpengyu")
    key_assignment = re.compile(r"OPENAI_API_KEY\s*=\s*[\"']?sk-")
    secret_key = re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")
    scanned_files = 0
    for path in release_facing_text_files():
        if not path.exists():
            issues.append(
                f"missing_release_file:{path.relative_to(ROOT).as_posix()}"
            )
            continue
        if path.suffix.lower() in {".docx", ".xlsx", ".pdf"}:
            continue
        scanned_files += 1
        text = path.read_text(encoding="utf-8", errors="ignore")
        relative = path.relative_to(ROOT).as_posix()
        if absolute_path.search(text):
            issues.append(f"absolute_workstation_path:{relative}")
        if key_assignment.search(text):
            issues.append(f"api_key_assignment:{relative}")
        if secret_key.search(text):
            issues.append(f"secret_like_key:{relative}")

    supplement_root = (
        ROOT
        / "outputs"
        / "supplementary_information_v1"
        / "supplementary_machine_readable"
    )
    if list(supplement_root.rglob("*.pdf")):
        issues.append("source_pdf_in_machine_readable_supplement")

    payload = {
        "audit_id": "manuscript_si_code_consistency_audit_v1",
        "generated_at": "2026-07-21",
        "status": "pass" if not issues else "fail",
        "issue_count": len(issues),
        "issues": issues,
        "reference_metrics": expected,
        "decision_metrics": {
            "agent_answered": 13,
            "agent_needs_review": 7,
        },
        "release_version": version,
        "release_facing_text_file_count": scanned_files,
        "claim_boundary": (
            "Passing this audit establishes internal consistency and release "
            "hygiene, not universal solid-waste generalization, formal Agent "
            "superiority, decision correctness or automated LCA."
        ),
    }
    return payload


def main() -> None:
    payload = build_audit()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(OUTPUT)
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    if payload["status"] != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
