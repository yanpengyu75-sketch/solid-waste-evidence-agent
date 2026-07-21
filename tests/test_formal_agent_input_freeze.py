from __future__ import annotations

import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_formal_agent_inputs_exclude_provisional_answers() -> None:
    audit = json.loads(
        (
            ROOT
            / "results/evidence_readiness_v3"
            / "formal_agent_input_freeze_audit.json"
        ).read_text(encoding="utf-8")
    )
    with (
        ROOT
        / "data/corpus/evidence_readiness_v3"
        / "formal_agent_input_manifest.csv"
    ).open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
        fields = stream
    assert audit["freeze_valid"] is True
    assert audit["eligible_question_packet_count"] == 33
    assert audit["agent_input_rows"] == 33
    assert audit["process_family_count"] == 6
    assert audit["runtime_manifest_contains_reference_values"] is False
    assert audit["all_inputs_not_used_for_tuning"] is True
    assert audit["formal_outputs_absent_before_run"] is True
    assert len(rows) == 33
    assert all(row["used_for_tuning"] == "False" for row in rows)
    forbidden = {
        "reference_outcome",
        "reference_values",
        "anchor_path",
        "question_packet_path",
    }
    assert not (forbidden & set(rows[0]))
