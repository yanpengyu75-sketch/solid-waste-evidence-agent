from __future__ import annotations

import json
from pathlib import Path

from scripts.freeze_decision_agent_inputs import build_manifest_rows


def test_manifest_uses_only_completed_packets_and_hides_reference(
    tmp_path: Path,
) -> None:
    packet_root = tmp_path / "packets"
    complete = packet_root / "paper_a"
    complete.mkdir(parents=True)
    (complete / "decision_question_packet.json").write_text(
        json.dumps(
            {
                "scientific_question": "Which route was preferred?",
                "decision_type": "top1_choice",
                "reference_choice": "hidden route",
                "evidence": [{"verified": True}],
                "machine_provisional_not_gold": True,
            }
        ),
        encoding="utf-8",
    )
    rows = build_manifest_rows(
        queue_rows=[
            {
                "paper_id": "paper_a",
                "doi": "10.test/a",
                "title": "A",
                "process_family": "leaching",
                "source_path": "paper_a.pdf",
                "source_sha256": "abc",
            },
            {
                "paper_id": "paper_b",
                "doi": "10.test/b",
                "title": "B",
                "process_family": "pyrolysis",
                "source_path": "paper_b.pdf",
                "source_sha256": "def",
            },
        ],
        batch_audit={
            "papers": [
                {"paper_id": "paper_a", "status": "completed"},
                {"paper_id": "paper_b", "status": "needs_review"},
            ]
        },
        packet_root=packet_root,
        max_claims=5,
    )
    assert len(rows) == 1
    assert rows[0]["paper_id"] == "paper_a"
    assert "reference_choice" not in rows[0]
    assert "packet_path" not in rows[0]
