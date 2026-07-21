from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_pre_annotation_metric_core_remains_unchanged() -> None:
    freeze = json.loads(
        (
            ROOT
            / "results/evidence_readiness_v3"
            / "formal_reference_evaluation_code_freeze_audit.json"
        ).read_text(encoding="utf-8")
    )
    frozen = {
        item["path"]: item["sha256"]
        for item in freeze["evaluation_files"]
    }
    for relative in [
        "src/solid_waste_lci_agent/formal_reference_evaluation.py",
        "src/solid_waste_lci_agent/selective_validation.py",
    ]:
        assert _sha(ROOT / relative) == frozen[relative]


def test_post_checkpoint_subset_blocks_confirmatory_claims() -> None:
    selection = json.loads(
        (
            ROOT
            / "configs/evidence_readiness_reference_subset_v1.json"
        ).read_text(encoding="utf-8")
    )
    assert selection["selected_reference_count"] == 20
    assert selection["reserve_reference_count"] == 13
    assert "confirmatory_superiority_over_direct_llm" in selection[
        "blocked_claim_scope"
    ]
