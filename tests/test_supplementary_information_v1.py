from __future__ import annotations

import csv
import json
import re
import zipfile
from pathlib import Path

from docx import Document


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs" / "supplementary_information_v1"
MACHINE = OUTPUT / "supplementary_machine_readable"


def read_csv(name: str) -> list[dict[str, str]]:
    with (MACHINE / name).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def test_supplementary_machine_counts_match_frozen_results() -> None:
    verified = read_csv("verified_fulltexts_101.csv")
    inputs = read_csv("formal_agent_inputs_33.csv")
    claims = read_csv("quantitative_claims_37.csv")
    reference = read_csv("exploratory_reference_item_results.csv")
    decisions = read_csv("decision_diagnostics_item_results.csv")
    assert len(verified) == 101
    assert len(inputs) == 33
    assert len(claims) == 37
    assert len(reference) == 60
    assert len(decisions) == 60
    assert all(row["outcome_quote_verified"] == "True" for row in claims)
    assert not any(
        row["accepted_for_reconstruction"] == "True" for row in claims
    )
    assert not any(
        row["accepted_for_decision_stress_test"] == "True"
        for row in claims
    )


def test_supplementary_docx_has_required_sections_and_no_placeholders() -> None:
    document = Document(OUTPUT / "Supplementary_Information_v1.docx")
    text = "\n".join(paragraph.text for paragraph in document.paragraphs)
    for required in (
        "Supplementary Methods",
        "Supplementary Notes",
        "Supplementary Tables",
        "Exact Agent system prompt",
        "Machine-readable Supplementary Data",
        "Supplementary References",
    ):
        assert required in text
    for forbidden in (
        "[RESULT]",
        "[VALUE]",
        "planned validation",
        "will benchmark",
        "two assessors",
    ):
        assert forbidden.lower() not in text.lower()


def test_supplementary_workbook_contains_expected_sheets() -> None:
    workbook = OUTPUT / "Supplementary_Tables_v1.xlsx"
    assert workbook.exists()
    with zipfile.ZipFile(workbook) as archive:
        workbook_xml = archive.read("xl/workbook.xml").decode("utf-8")
    for sheet in (
        "README",
        "Study_Flow",
        "Verified_Fulltexts",
        "Agent_Inputs",
        "Claims",
        "Blockers",
        "Conditions",
        "Agent_Items",
        "Reference_Summary",
        "Reference_Items",
        "Decision_Items",
        "Claim_Map",
    ):
        assert f'name="{sheet}"' in workbook_xml


def test_machine_package_excludes_pdfs_secrets_and_absolute_user_paths() -> None:
    assert not list(MACHINE.rglob("*.pdf"))
    api_key_assignment = "OPENAI_API_" + "KEY="
    absolute_user_path = "/Users/" + "yanpengyu"
    for path in MACHINE.rglob("*"):
        if not path.is_file() or path.suffix.lower() in {".xlsx", ".docx"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        assert not re.search(r"\bsk-[A-Za-z0-9_-]{20,}\b", text)
        assert api_key_assignment not in text
        assert absolute_user_path not in text


def test_release_manifest_matches_files() -> None:
    manifest = json.loads(
        (OUTPUT / "supplementary_release_manifest.json").read_text()
    )
    assert manifest["file_count"] == len(manifest["files"])
    assert not any(
        "_docx_qa/" in row["relative_path"]
        or "_xlsx_qa/" in row["relative_path"]
        for row in manifest["files"]
    )
    assert any(
        row["relative_path"] == "Supplementary_Information_v1.docx"
        for row in manifest["files"]
    )
    assert any(
        row["relative_path"] == "Supplementary_Tables_v1.xlsx"
        for row in manifest["files"]
    )
