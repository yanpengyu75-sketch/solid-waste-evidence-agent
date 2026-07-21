from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_runtime_batch_does_not_read_question_packets_or_anchors() -> None:
    path = ROOT / "scripts/run_formal_claim_agent_batch.py"
    source = path.read_text(encoding="utf-8")
    ast.parse(source)
    assert "question_packet_root" not in source
    assert "reference_outcome" not in source
    assert "formal_question_packets" not in source
    assert "anchor" not in source.casefold()


def test_execution_audit_is_separate_from_runtime_batch() -> None:
    runtime = (
        ROOT / "scripts/run_formal_claim_agent_batch.py"
    ).read_text(encoding="utf-8")
    audit = (
        ROOT / "scripts/audit_formal_claim_agent_execution.py"
    ).read_text(encoding="utf-8")
    assert "run_claim_readiness_agent" in runtime
    assert "select_anchor_candidate" not in runtime
    assert "select_anchor_candidate" in audit
