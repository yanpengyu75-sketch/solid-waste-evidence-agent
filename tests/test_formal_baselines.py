from __future__ import annotations

import ast
from pathlib import Path

from solid_waste_lci_agent.formal_baselines import (
    run_direct_llm_baseline,
    run_keyword_rule_baseline,
)
from solid_waste_lci_agent.ingest import ingest_document


ROOT = Path(__file__).resolve().parents[1]


class FakeClient:
    def chat_json_schema(self, *args, **kwargs):
        return {
            "answer_status": "answered",
            "outcome_kind": "scalar",
            "values": [82.5],
            "unit_or_type": "%",
            "basis": None,
            "page": 2,
            "locator": "Results",
            "quote": "Copper recovery reached 82.5% after 60 min.",
            "confidence": 0.9,
        }


def test_keyword_rule_avoids_question_condition_number(tmp_path: Path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\nMethods used 60 min.\n"
        "[PAGE 2]\nCopper recovery reached 82.5% after 60 min.",
        encoding="utf-8",
    )
    answer = run_keyword_rule_baseline(
        ingest_document(source),
        "What copper recovery was reached after 60 min?",
    )
    assert answer.answer_status == "answered"
    assert answer.values == [82.5]
    assert answer.unit_or_type == "%"
    assert answer.page == 2
    assert answer.quote_verified is True


def test_direct_llm_records_quote_check_without_gating_answer(
    tmp_path: Path,
) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\nIntroduction.\n"
        "[PAGE 2]\nCopper recovery reached 82.5% after 60 min.",
        encoding="utf-8",
    )
    answer = run_direct_llm_baseline(
        ingest_document(source),
        "What copper recovery was reached?",
        client=FakeClient(),
    )
    assert answer.answer_status == "answered"
    assert answer.values == [82.5]
    assert answer.quote_verified is True


def test_formal_baseline_runtime_cannot_read_answers_or_agent_outputs() -> None:
    path = ROOT / "scripts/run_formal_baseline_batch.py"
    source = path.read_text(encoding="utf-8")
    ast.parse(source)
    forbidden = (
        "formal_question_packets",
        "reference_outcome",
        "provisional",
        "formal_agent_runs",
        "single_expert_reference",
        "anchor",
    )
    for token in forbidden:
        assert token not in source.casefold()
