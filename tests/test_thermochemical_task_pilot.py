from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PILOT_DIR = (
    ROOT
    / "data/corpus/discovery/open_world_tasks"
    / "thermochemical_product_yield_development_v1"
)
RUNS_DIR = (
    ROOT
    / "results/task_runs"
    / "thermochemical_product_yield_development_v1"
)


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_thermochemical_pilot_is_development_only_and_schema_consistent() -> None:
    pilot = read_json(
        ROOT / "configs/task_pilots/thermochemical_development_v1.json"
    )
    compiled = read_json(PILOT_DIR / "compiled_task_pilot_llm.json")
    assert pilot["used_for_tuning"] is True
    assert pilot["eligible_for_formal_evaluation"] is False
    assert compiled["formal_freeze_status"] == (
        "blocked_pending_corpus_audit"
    )
    accepted = [
        item
        for item in compiled["corpus_signal"]["model_proposal_audit"]
        if item["accepted"]
    ]
    assert [item["field_id"] for item in accepted] == ["heating_rate"]
    assert accepted[0]["verified_support_documents"] == [0, 2]
    assert all(
        evidence["quote_verified"]
        for evidence in accepted[0]["evidence"]
    )

    results = []
    for paper in pilot["papers"]:
        run_dir = RUNS_DIR / paper["paper_id"]
        result = read_json(run_dir / "task_run_result.json")
        run_compiled = read_json(run_dir / "compiled_task.json")
        assert result["status"] in {"completed", "needs_review", "abstained"}
        assert run_compiled["schema_hash"] == compiled["schema_hash"]
        results.append(result)
    assert sum(item["extracted_record_count"] for item in results) == 15
    assert sum(item["model_ready_row_count"] for item in results) == 12


def test_thermochemical_pilot_audit_forbids_formal_claim() -> None:
    audit = read_json(PILOT_DIR / "development_run_audit.json")
    assert audit["all_expected_runs_present"] is True
    assert audit["all_schema_hashes_match"] is True
    assert audit["pilot_execution_complete"] is True
    assert audit["formal_performance_claim_allowed"] is False
    assert audit["eligible_for_formal_evaluation"] is False
