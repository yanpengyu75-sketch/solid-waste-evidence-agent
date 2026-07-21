from __future__ import annotations

from solid_waste_lci_agent.decision_preservation_validation import (
    SyntheticAccuracyScenario,
    build_synthetic_accuracy_scenario,
)

from scripts.freeze_decision_preservation_candidate_frame import (
    build_candidate_frame,
)
from scripts.freeze_decision_preservation_retrieval_reserve import (
    build_reserve,
)


def _candidate(
    paper_id: str,
    family: str,
    *,
    doi: str | None = None,
    title: str = "Optimization of waste recovery performance",
) -> dict[str, str]:
    return {
        "candidate_id": paper_id,
        "process_family": family,
        "doi": doi or f"10.1000/{paper_id}",
        "title": title,
        "publication_year": "2025",
        "journal": "Test Journal",
        "oa_status": "gold",
        "oa_url": f"https://example.org/{paper_id}.pdf",
        "publisher_pdf_url": "",
        "machine_triage_status": "include_candidate",
        "repository_history_status": "not_found_in_repository_history",
    }


def test_one_error_in_34_is_97_percent_not_exactly_98() -> None:
    result = build_synthetic_accuracy_scenario(
        SyntheticAccuracyScenario(
            scenario_id="one_error_in_34",
            sample_size=34,
            error_count=1,
            requested_accuracy_label=0.98,
        )
    )
    assert result["observed_accuracy"] == 33 / 34
    assert result["observed_error_rate"] == 1 / 34
    assert result["requested_label_matches_observed"] is False
    assert result["artifact_class"] == "synthetic_only"
    assert result["paper_claim_status"] == "not_for_paper_claim"


def test_exact_98_percent_with_one_error_requires_50_items() -> None:
    result = build_synthetic_accuracy_scenario(
        SyntheticAccuracyScenario(
            scenario_id="exact_98",
            sample_size=50,
            error_count=1,
            requested_accuracy_label=0.98,
        )
    )
    assert result["observed_accuracy"] == 0.98
    assert result["observed_error_rate"] == 0.02
    assert result["requested_label_matches_observed"] is True


def test_candidate_frame_excludes_historical_items_and_balances() -> None:
    families = ["family_a", "family_b"]
    rows = [
        _candidate(f"{family}_{index}", family)
        for family in families
        for index in range(4)
    ]
    config = {
        "selection_seed": "test",
        "family_candidate_quotas": {
            "family_a": 2,
            "family_b": 2,
        },
        "candidate_frame_size": 4,
        "target_evaluable_decision_items": 2,
        "designed_at": "2026-07-20",
        "claim_boundary": "test",
    }
    excluded_id = "family_a_0"
    output, audit = build_candidate_frame(
        rows,
        config,
        excluded_paper_ids={excluded_id},
        excluded_dois=set(),
    )
    assert audit["freeze_valid"] is True
    assert excluded_id not in {row["paper_id"] for row in output}
    assert audit["family_counts"] == {
        "family_a": 2,
        "family_b": 2,
    }
    assert all(
        row["eligible_for_agent_input"] is False for row in output
    )


def test_reserve_excludes_wave1_and_historical_items() -> None:
    rows = [
        _candidate(f"paper_{index}", "family_a")
        for index in range(5)
    ]
    reserve, audit = build_reserve(
        rows,
        primary_ids={"paper_0"},
        primary_dois=set(),
        excluded_ids={"paper_1"},
        excluded_dois=set(),
        selection_seed="reserve-test",
    )
    assert audit["freeze_valid"] is True
    assert {row["paper_id"] for row in reserve} == {
        "paper_2",
        "paper_3",
        "paper_4",
    }
    assert audit["wave1_paper_id_overlap"] == []
    assert audit["historical_paper_id_overlap"] == []
