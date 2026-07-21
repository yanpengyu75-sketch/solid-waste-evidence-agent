from __future__ import annotations

import csv
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from scripts.audit_manuscript_release_consistency_v1 import build_audit


ROOT = Path(__file__).resolve().parents[1]


def test_release_metadata_is_complete_and_version_aligned() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    version = project["project"]["version"]
    assert project["project"]["license"] == "MIT"
    assert project["project"]["readme"] == "README.md"
    assert project["tool"]["pytest"]["ini_options"]["pythonpath"] == [
        ".",
        "src",
    ]
    citation = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
    zenodo = json.loads((ROOT / ".zenodo.json").read_text(encoding="utf-8"))
    assert f"version: {version}" in citation
    assert "Heilongjiang University of Science and Technology" in citation
    assert "yanpengyu75@gmail.com" in citation
    assert (
        "https://github.com/yanpengyu75-sketch/solid-waste-evidence-agent"
        in citation
    )
    assert zenodo["version"] == version
    assert (
        zenodo["creators"][0]["affiliation"]
        == "Heilongjiang University of Science and Technology"
    )
    assert project["project"]["authors"] == [
        {
            "name": "Pengyu Yan",
            "email": "yanpengyu75@gmail.com",
        }
    ]
    assert project["project"]["urls"]["Repository"] == (
        "https://github.com/yanpengyu75-sketch/solid-waste-evidence-agent"
    )
    assert (ROOT / "LICENSE").read_text().startswith("MIT License")
    assert (ROOT / "requirements-lock.txt").exists()


def test_background_process_index_uses_repository_relative_paths() -> None:
    index_path = (
        ROOT
        / "data"
        / "background_databases"
        / "background_process_index.csv"
    )
    if not index_path.exists():
        pytest.skip("Licensed background-database index is not redistributed.")
    with index_path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 3259
    assert all(not Path(row["archive_path"]).is_absolute() for row in rows)
    private_home = "/Users/" + "yanpengyu"
    assert not any(private_home in row["archive_path"] for row in rows)
    assert b"\r\n" not in index_path.read_bytes()


def test_release_facing_manuscript_and_source_data_are_consistent() -> None:
    audit = build_audit()
    assert audit["status"] == "pass", audit["issues"]
    assert audit["issue_count"] == 0


def test_bare_pytest_can_import_scripts_namespace() -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "--collect-only",
            "-q",
            "tests/test_paper_claim_gate.py",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def test_generated_packaging_metadata_is_not_tracked_and_is_ignored() -> None:
    ignore_rules = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "*.egg-info/" in ignore_rules.splitlines()
    tracked = subprocess.check_output(
        ["git", "ls-files"],
        cwd=ROOT,
        text=True,
    ).splitlines()
    assert not any(".egg-info/" in path for path in tracked)
    for path in ROOT.rglob("*.egg-info"):
        result = subprocess.run(
            ["git", "check-ignore", "-q", str(path)],
            cwd=ROOT,
        )
        assert result.returncode == 0


def test_public_export_policy_excludes_licensed_and_source_materials() -> None:
    from scripts.export_public_repository_v1 import (
        is_public_path,
        audit_payload,
    )

    assert not is_public_path(
        "data/background_databases/user_provided/ecoinvent.xlsx"
    )
    assert is_public_path("src/solid_waste_lci_agent/ecoinvent_excel.py")
    assert is_public_path(
        "src/solid_waste_lci_agent/ecoinvent_excel.py",
        source_only=True,
    )
    assert is_public_path(
        "scripts/run_claim_readiness_agent.py",
        source_only=True,
    )
    assert is_public_path("configs/evidence_readiness_contract_v1.json",
                          source_only=True)
    assert not is_public_path(
        "outputs/paper_results_v1/full_empirical_manuscript_v1.docx",
        source_only=True,
    )
    assert not is_public_path(
        "results/evidence_readiness_v3/formal_agent_batch_run_audit.json",
        source_only=True,
    )
    assert not is_public_path(
        "data/corpus/evidence_readiness_v3/formal_agent_input_manifest.csv",
        source_only=True,
    )
    assert not is_public_path(
        "docs/repository_release_and_archive_checklist_v1.md",
        source_only=True,
    )
    assert not is_public_path("data/corpus/fulltext/example.pdf")
    assert not is_public_path("results/chat_sessions/session.json")
    assert not is_public_path("outputs/formal_reference_v1/reference.xlsx")
    assert is_public_path(
        "outputs/paper_results_v1/figures/"
        "Figure_1_study_flow_and_fail_closed.pdf"
    )
    assert audit_payload("README.md", b"safe public text") == []
    assert audit_payload(
        "unsafe.txt",
        b"/Users/" + b"yanpengyu/Documents/private",
    )
