from __future__ import annotations

import json
from pathlib import Path

from scripts.freeze_claim_external_challenge import build_freeze_audit


ROOT = Path(__file__).resolve().parents[1]


def test_external_v2_freeze_checks_questions_and_evaluation_code() -> None:
    config_path = (
        ROOT / "configs/evidence_readiness_external_challenge_v2.json"
    )
    config = json.loads(config_path.read_text(encoding="utf-8"))
    audit = build_freeze_audit(config_path)
    assert audit["all_checks_pass"] is True
    assert audit[
        "all_scientific_questions_match_frozen_anchors"
    ] is True
    assert len(audit["frozen_evaluation_files"]) == 2
    assert len(config["papers"]) == 6
    assert len(
        {paper["process_stratum"] for paper in config["papers"]}
    ) == 3
