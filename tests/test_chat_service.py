from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from solid_waste_lci_agent.chat_service import (
    ChatService,
    safe_filename,
)


SOURCE_TEXT = (
    "Spent catalyst waste was washed and leached for nickel recovery. "
    "The reported batch used 1 kg of spent catalyst."
)


class FixtureClient:
    def __init__(self, **kwargs):
        self.kwargs = kwargs

    def chat_json_schema(self, *args, **kwargs):
        return {
            "status": "answered",
            "answer": "论文报告了清洗和浸出步骤。",
            "citations": [
                {
                    "page": 1,
                    "locator": "Methods",
                    "quote": (
                        "Spent catalyst waste was washed and leached "
                        "for nickel recovery."
                    ),
                }
            ],
        }


def fixture_runner(input_path, output_dir, **kwargs):
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    extraction = {
        "document_id": "doc_fixture",
        "archetype": "unit_operation_graph",
        "title": None,
        "source_id": "fixture",
        "waste_names": ["spent catalyst"],
        "valorization_route": "nickel recovery",
        "target_product": "nickel product",
        "functional_unit": None,
        "allocation_mode": "not_reported",
        "flows": [
            {
                "flow_id": "f1",
                "name": "spent catalyst",
                "role": "waste_feed",
                "quantity": {
                    "value": 1,
                    "unit": "kg",
                    "status": "reported",
                    "evidence": {
                        "page": 1,
                        "locator": "Methods",
                        "table_or_figure": None,
                        "quote": "1 kg of spent catalyst",
                        "evidence_type": "text",
                        "verified": True,
                        "verification_note": "fixture",
                    },
                },
                "source_operation_id": None,
                "target_operation_id": "op1",
                "background_query_name": None,
                "geography": None,
            }
        ],
        "operations": [
            {
                "operation_id": "op1",
                "name": "washing and leaching",
                "operation_type": "leaching_extraction",
                "input_flow_ids": ["f1"],
                "output_flow_ids": [],
                "electricity": {
                    "value": None,
                    "unit": "kWh",
                    "status": "not_reported",
                    "evidence": {},
                },
                "heat": {
                    "value": None,
                    "unit": "MJ",
                    "status": "not_reported",
                    "evidence": {},
                },
                "temperature": {
                    "value": None,
                    "unit": "C",
                    "status": "not_reported",
                    "evidence": {},
                },
                "duration": {
                    "value": None,
                    "unit": "h",
                    "status": "not_reported",
                    "evidence": {},
                },
                "evidence": {
                    "page": 1,
                    "locator": "Methods",
                    "table_or_figure": None,
                    "quote": (
                        "Spent catalyst waste was washed and leached "
                        "for nickel recovery."
                    ),
                    "evidence_type": "text",
                    "verified": True,
                    "verification_note": "fixture",
                },
            }
        ],
        "performance_metrics": [],
        "conflicts": [],
        "notes": [],
    }
    run_result = {
        "run_id": "run_fixture",
        "status": "needs_review",
        "selected_archetype": "unit_operation_graph",
        "review_items": ["operation.op1.energy_inventory"],
        "abstention": None,
    }
    downstream = {
        "unresolved": ["operation.op1.energy_inventory"],
        "impacts_per_functional_output": None,
    }
    passport = {
        "waste_names": ["spent catalyst"],
        "valorization_route": "nickel recovery",
        "target_product": "nickel product",
        "functional_unit": "reported product-flow quantity",
    }
    for name, value in {
        "extraction.json": extraction,
        "run_result.json": run_result,
        "downstream.json": downstream,
        "passport.json": passport,
        "document.json": {"source_name": Path(input_path).name},
    }.items():
        (output / name).write_text(
            json.dumps(value),
            encoding="utf-8",
        )
    return SimpleNamespace(
        status="needs_review",
        selected_archetype="unit_operation_graph",
    )


def wait_until_idle(
    service: ChatService,
    session_id: str,
    timeout: float = 2.0,
) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        state = service.get_session(session_id)
        if state["state"] != "running":
            return state
        time.sleep(0.01)
    raise AssertionError("session did not become idle")


def test_safe_filename_rejects_unsupported_type() -> None:
    assert safe_filename("../论文 1.pdf") == "论文_1.pdf"
    with pytest.raises(ValueError):
        safe_filename("paper.docx")


def test_chat_session_runs_analysis_and_quick_questions(
    tmp_path: Path,
) -> None:
    service = ChatService(
        tmp_path,
        runner=fixture_runner,
        client_factory=FixtureClient,
    )
    state = service.create_session()
    session_id = state["session_id"]
    state = service.upload(
        session_id,
        filename="paper.txt",
        content=SOURCE_TEXT.encode(),
    )
    assert state["state"] == "ready"

    service.send_message(session_id, "开始分析")
    state = wait_until_idle(service, session_id)
    assert state["state"] == "needs_review"
    assert state["summary"]["flow_count"] == 1
    assert len(state["summary"]["operations"]) == 1
    assert state["summary"]["evidence"]["verified"] == 2

    state = service.send_message(session_id, "展示过程图")
    assert "washing and leaching" in state["messages"][-1]["content"]
    assert service.artifact_path(
        session_id,
        "passport.json",
    ).exists()


def test_free_form_question_returns_verified_page_citation(
    tmp_path: Path,
) -> None:
    service = ChatService(
        tmp_path,
        runner=fixture_runner,
        client_factory=FixtureClient,
    )
    state = service.create_session()
    session_id = state["session_id"]
    service.upload(
        session_id,
        filename="paper.txt",
        content=SOURCE_TEXT.encode(),
    )
    service.send_message(session_id, "开始分析")
    wait_until_idle(service, session_id)

    service.send_message(session_id, "论文具体采用了什么处理步骤？")
    state = wait_until_idle(service, session_id)
    answer = state["messages"][-1]
    assert "清洗和浸出" in answer["content"]
    assert answer["citations"][0]["verified"] is True


def test_specialized_extraction_gets_display_graph_and_inventory_count(
    tmp_path: Path,
) -> None:
    service = ChatService(tmp_path)
    extraction = {
        "archetype": "material_substitution",
        "records": [
            {
                "record_id": "mix_10",
                "fields": [
                    {"name": "cement_kg_m3", "status": "reported"},
                    {"name": "waste_kg_m3", "status": "reported"},
                    {"name": "water_kg_m3", "status": "not_reported"},
                ],
            }
        ],
        "global_fields": [
            {
                "name": "crushing_reported",
                "value": True,
                "status": "reported",
            },
            {
                "name": "milling_reported",
                "value": True,
                "status": "reported",
            },
        ],
    }

    assert service._inventory_count(extraction) == 4
    operations = service._display_operations(extraction)
    assert [item["name"] for item in operations] == [
        "破碎",
        "研磨",
        "替代配方与成型",
    ]
