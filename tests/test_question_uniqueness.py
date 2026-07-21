from __future__ import annotations

import json

from solid_waste_lci_agent.question_uniqueness import (
    audit_packet_uniqueness,
)


def test_uniqueness_uses_nearest_number_to_metric_basis(tmp_path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\n"
        "This approach enhanced lithium recovery to 59.47% with 100% "
        "selectivity by stabilizing lithium as Li2CO3.",
        encoding="utf-8",
    )
    packet = tmp_path / "packet.json"
    packet.write_text(
        json.dumps(
            {
                "packet_id": "packet",
                "document_id": "doc",
                "scientific_question": "What lithium recovery was achieved?",
                "required_keywords": [
                    "lithium recovery",
                    "selectivity",
                    "Li2CO3",
                ],
                "reference_outcome": {
                    "kind": "scalar",
                    "values": [59.47],
                    "unit_or_type": "%",
                    "basis": "lithium recovery",
                    "evidence": {
                        "page": 1,
                        "locator": "Results",
                        "table_or_figure": None,
                        "quote": (
                            "This approach enhanced lithium recovery to "
                            "59.47% with 100% selectivity by stabilizing "
                            "lithium as Li2CO3."
                        ),
                        "verified": True,
                        "verification_note": "test",
                    },
                },
                "machine_provisional_not_gold": True,
                "selection_reason": "test",
            }
        ),
        encoding="utf-8",
    )
    audit = audit_packet_uniqueness(source, packet)
    assert audit["same_metric_numeric_candidates"] == [59.47]
    assert audit["status"] == "unique_numeric_candidate"


def test_uncertainty_is_not_mistaken_for_metric_value(tmp_path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\n"
        "Pure NMC black mass achieved a lithium recovery of 95.7 ± 0.31% "
        "with complete selectivity.",
        encoding="utf-8",
    )
    packet = tmp_path / "packet.json"
    packet.write_text(
        json.dumps(
            {
                "packet_id": "packet",
                "document_id": "doc",
                "scientific_question": (
                    "What lithium recovery did pure NMC black mass achieve?"
                ),
                "required_keywords": [
                    "Pure NMC black mass",
                    "lithium recovery",
                ],
                "reference_outcome": {
                    "kind": "scalar",
                    "values": [95.7],
                    "unit_or_type": "%",
                    "basis": "lithium recovery",
                    "evidence": {
                        "page": 1,
                        "locator": "Results",
                        "table_or_figure": None,
                        "quote": (
                            "Pure NMC black mass achieved a lithium recovery "
                            "of 95.7 ± 0.31% with complete selectivity."
                        ),
                        "verified": True,
                        "verification_note": "test",
                    },
                },
                "machine_provisional_not_gold": True,
                "selection_reason": "test",
            }
        ),
        encoding="utf-8",
    )
    audit = audit_packet_uniqueness(source, packet)
    assert audit["same_metric_numeric_candidates"] == [95.7]
    assert audit["status"] == "unique_numeric_candidate"
