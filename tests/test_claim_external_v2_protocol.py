from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_external_v2_protocol_freezes_query_before_agent_run() -> None:
    path = (
        ROOT
        / "configs/evidence_readiness_external_challenge_v2_protocol.json"
    )
    protocol = json.loads(path.read_text(encoding="utf-8"))
    assert protocol["baseline_core_commit"] == "32c4e69"
    assert protocol["used_for_tuning"] is False
    assert protocol["eligible_for_core_or_prompt_changes_after_run"] is False
    question = protocol["question_and_anchor_protocol"]
    assert "without revealing the numeric answer" in question[
        "question_scope"
    ]
    assert "before any Agent run" in question[
        "question_anchor_freeze_order"
    ]
    assert protocol["run_protocol"]["single_primary_run_per_paper"] is True
    assert protocol["run_protocol"]["rerun_policy"].startswith(
        "A technical failure"
    )


def test_external_v2_protocol_requires_cross_process_coverage() -> None:
    path = (
        ROOT
        / "configs/evidence_readiness_external_challenge_v2_protocol.json"
    )
    protocol = json.loads(path.read_text(encoding="utf-8"))
    assert protocol["target_paper_count"] >= 6
    assert len(protocol["required_process_strata"]) >= 3
    assert (
        protocol["outcome_coverage_goal"][
            "minimum_distinct_outcome_kinds"
        ]
        >= 3
    )
