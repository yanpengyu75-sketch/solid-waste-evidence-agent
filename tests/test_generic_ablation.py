from __future__ import annotations

import pandas as pd

from solid_waste_lci_agent.generic_ablation import (
    evaluate_ablation_variants,
)


def test_full_agent_reduces_error_acceptance_in_synthetic_judgements() -> None:
    frame = pd.DataFrame(
        [
            {
                "paper_id": "p1",
                "process_family": "thermal",
                "field_id": "f1",
                "gold_reported": True,
                "predicted_reported": True,
                "evidence_verified": True,
                "unit_valid": True,
                "conflict_free": True,
                "value_correct": True,
                "evidence_correct": True,
            },
            {
                "paper_id": "p2",
                "process_family": "leaching",
                "field_id": "f2",
                "gold_reported": True,
                "predicted_reported": True,
                "evidence_verified": False,
                "unit_valid": True,
                "conflict_free": True,
                "value_correct": False,
                "evidence_correct": False,
            },
        ]
    )
    results = {
        row["variant"]: row
        for row in evaluate_ablation_variants(
            frame,
            {
                "schema_only": [],
                "full_agent": [
                    "evidence_verified",
                    "unit_valid",
                    "conflict_free",
                ],
            },
        )
    }
    assert results["schema_only"]["error_acceptance_rate"] == 0.5
    assert results["full_agent"]["error_acceptance_rate"] == 0
    assert results["full_agent"]["field_coverage"] == 0.5
