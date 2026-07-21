from __future__ import annotations

import csv
import json
from pathlib import Path

from solid_waste_lci_agent.corpus_study import (
    audit_corpus_study,
    load_paper_manifest,
    normalize_doi,
    select_annotation_overlap,
    validate_record_splits,
)


ROOT = Path(__file__).resolve().parents[1]


def config() -> dict:
    return {
        "study_id": "test",
        "version": "1",
        "primary_domain": "test domain",
        "target_papers": 3,
        "gold_target_papers": 2,
        "annotation_overlap_fraction": 0.5,
        "annotation_overlap_seed": 17,
        "allowed_splits": [
            "train",
            "validation",
            "sealed_test",
            "unassigned",
        ],
        "planned_split_counts": {
            "train": 1,
            "validation": 1,
            "sealed_test": 1,
        },
        "publication_eligible_status": "publication_eligible",
        "agent_generality": {
            "core_change_requires_transfer_regression": True,
            "sealed_test_must_not_drive_agent_changes": True,
            "minimum_transfer_process_families": 3,
        },
        "gold_isolation": {
            "agent_runtime_must_not_read_gold": True,
            "forbidden_source_path_tokens": [
                "/gold/",
                "gold.json",
                "_gold.",
            ]
        },
    }


def row(
    paper_id: str,
    *,
    doi: str = "",
    status: str = "publication_eligible",
    split: str = "train",
    gold: bool = True,
    group: str = "",
) -> dict:
    return {
        "paper_id": paper_id,
        "doi": normalize_doi(doi),
        "title": paper_id,
        "journal": "Journal",
        "year": "2025",
        "subdomain": "binder",
        "source_path": "",
        "gold_path": "",
        "development_status": status,
        "split": split,
        "gold_candidate": gold,
        "author_group": group,
        "included": True,
        "notes": "",
    }


def test_repository_seed_manifest_is_valid_but_not_publication_ready() -> None:
    cfg_path = ROOT / "configs/literature_to_model_study_v1.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    rows = load_paper_manifest(ROOT / cfg["paper_manifest"])
    report, overlap = audit_corpus_study(cfg, rows, root=ROOT)
    assert report["error_count"] == 0
    assert report["publication_eligible_papers"] == 0
    assert report["discovery_candidate_pool_target"] == 300
    assert (
        report["formal_sample_size_status"]
        == "blocked_pending_sample_size_justification"
    )
    assert report["target_papers"] is None
    assert report["papers_remaining"] is None
    assert report["gold_target_papers"] is None
    assert (
        report["human_annotation_design"]
        == "single_expert_blinded_reference_and_gold"
    )
    assert (
        report["annotation_overlap_status"]
        == "not_frozen_pending_precision_and_human_availability"
    )
    assert report["annotation_overlap_fraction"] is None
    assert not report["ready_for_sealed_evaluation"]
    assert overlap == []


def test_normalize_doi_removes_resolver_prefix() -> None:
    assert (
        normalize_doi("https://doi.org/10.1000/ABC")
        == "10.1000/abc"
    )


def test_duplicate_doi_is_an_error(tmp_path: Path) -> None:
    rows = [
        row("a", doi="10.1/same"),
        row("b", doi="https://doi.org/10.1/SAME", split="validation"),
        row("c", doi="10.1/c", split="sealed_test"),
    ]
    report, _ = audit_corpus_study(config(), rows, root=tmp_path)
    assert "duplicate_doi" in {
        issue["code"] for issue in report["issues"]
    }


def test_development_paper_cannot_enter_official_split(
    tmp_path: Path,
) -> None:
    rows = [
        row(
            "a",
            status="adaptation",
            split="sealed_test",
            gold=False,
        )
    ]
    report, _ = audit_corpus_study(config(), rows, root=tmp_path)
    codes = {issue["code"] for issue in report["issues"]}
    assert "development_paper_in_official_split" in codes


def test_author_group_cannot_cross_splits(tmp_path: Path) -> None:
    rows = [
        row("a", split="train", group="lab1"),
        row("b", split="sealed_test", group="lab1"),
        row("c", split="validation", group="lab2"),
    ]
    report, _ = audit_corpus_study(config(), rows, root=tmp_path)
    assert "author_group_leakage" in {
        issue["code"] for issue in report["issues"]
    }


def test_overlap_selection_is_seeded() -> None:
    rows = [row("a"), row("b"), row("c"), row("d")]
    first = select_annotation_overlap(rows, fraction=0.5, seed=9)
    second = select_annotation_overlap(rows, fraction=0.5, seed=9)
    assert [item["paper_id"] for item in first] == [
        item["paper_id"] for item in second
    ]
    assert len(first) == 2


def test_overlap_fraction_is_exact_across_small_strata() -> None:
    rows = []
    for index in range(6):
        item = row(str(index))
        item["subdomain"] = f"group-{index % 3}"
        rows.append(item)
    selected = select_annotation_overlap(rows, fraction=0.2, seed=9)
    assert len(selected) == 2


def test_unconfirmed_second_annotator_cannot_have_fixed_overlap(
    tmp_path: Path,
) -> None:
    cfg = config()
    cfg.pop("annotation_overlap_fraction")
    cfg.pop("annotation_overlap_seed")
    cfg["human_annotation_plan"] = {
        "current_design": "single_expert_blinded_reference_and_gold",
        "second_qualified_annotator_status": "not_confirmed",
        "overlap_status": "frozen",
        "overlap_fraction": 0.2,
        "overlap_seed": 17,
        "agreement_claim_allowed": True,
        "adjudication_claim_allowed": True,
    }
    report, _ = audit_corpus_study(cfg, [], root=tmp_path)
    assert "unavailable_second_annotator_assumed" in {
        issue["code"] for issue in report["issues"]
    }


def test_gold_path_is_rejected_from_agent_source(tmp_path: Path) -> None:
    bad = row("a")
    bad["source_path"] = "data/gold/a.pdf"
    report, _ = audit_corpus_study(config(), [bad], root=tmp_path)
    assert "gold_leakage_in_source_path" in {
        issue["code"] for issue in report["issues"]
    }


def test_gold_artifact_must_be_isolated_from_runtime_source(
    tmp_path: Path,
) -> None:
    bad = row("a")
    bad["source_path"] = "paper.pdf"
    bad["gold_path"] = "paper.pdf"
    (tmp_path / "paper.pdf").write_text("fixture", encoding="utf-8")
    report, _ = audit_corpus_study(config(), [bad], root=tmp_path)
    codes = {issue["code"] for issue in report["issues"]}
    assert "source_equals_gold" in codes
    assert "gold_outside_isolated_root" in codes


def test_planned_split_counts_must_sum_to_target(tmp_path: Path) -> None:
    cfg = config()
    cfg["planned_split_counts"]["train"] = 2
    report, _ = audit_corpus_study(cfg, [], root=tmp_path)
    assert "planned_split_total" in {
        issue["code"] for issue in report["issues"]
    }


def test_split_count_cannot_exceed_frozen_plan(tmp_path: Path) -> None:
    rows = [
        row("a", split="train"),
        row("b", split="train"),
        row("c", split="sealed_test"),
    ]
    report, _ = audit_corpus_study(config(), rows, root=tmp_path)
    assert "split_exceeds_plan" in {
        issue["code"] for issue in report["issues"]
    }


def test_runtime_gold_isolation_cannot_be_disabled(
    tmp_path: Path,
) -> None:
    cfg = config()
    cfg["gold_isolation"]["agent_runtime_must_not_read_gold"] = False
    report, _ = audit_corpus_study(cfg, [], root=tmp_path)
    assert "gold_runtime_isolation_disabled" in {
        issue["code"] for issue in report["issues"]
    }


def test_generality_guards_cannot_be_disabled(tmp_path: Path) -> None:
    cfg = config()
    cfg["agent_generality"]["core_change_requires_transfer_regression"] = False
    cfg["agent_generality"]["minimum_transfer_process_families"] = 2
    report, _ = audit_corpus_study(cfg, [], root=tmp_path)
    codes = {issue["code"] for issue in report["issues"]}
    assert (
        "generality_guard_disabled_"
        "core_change_requires_transfer_regression"
    ) in codes
    assert "insufficient_transfer_families" in codes


def test_records_from_one_paper_cannot_cross_splits(
    tmp_path: Path,
) -> None:
    records = tmp_path / "records.csv"
    with records.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=["record_id", "paper_id", "split"]
        )
        writer.writeheader()
        writer.writerow(
            {"record_id": "r1", "paper_id": "a", "split": "train"}
        )
        writer.writerow(
            {
                "record_id": "r2",
                "paper_id": "a",
                "split": "sealed_test",
            }
        )
    issues = validate_record_splits(records, [row("a", split="train")])
    codes = {issue.code for issue in issues}
    assert "record_split_mismatch" in codes
    assert "paper_records_cross_splits" in codes
