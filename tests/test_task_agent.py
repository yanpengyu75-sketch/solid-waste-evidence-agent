from __future__ import annotations

from pathlib import Path
import json

import pytest

from solid_waste_lci_agent.ingest import ingest_document
from solid_waste_lci_agent.task_compiler import (
    compile_task_spec,
    load_task_spec,
)
from solid_waste_lci_agent.task_agent import (
    canonicalize_task_value,
    run_task_conditioned_agent,
)


ROOT = Path(__file__).resolve().parents[1]


class FakeTaskClient:
    mode = "fake"
    model = "fake-task-model"
    available = True

    def __init__(self, payload: dict) -> None:
        self.payload = payload

    def chat_json_schema(
        self,
        system: str,
        user: str,
        schema: dict,
        schema_name: str,
    ) -> dict:
        assert "FIELD CONTRACT" in user
        assert schema_name == "task_paper_extraction"
        assert "$defs" not in schema
        return self.payload


def development_texts(tmp_path: Path) -> list[Path]:
    paths = []
    for index, text in enumerate(
        [
            "Recovery rate depends on temperature and leaching time.",
            "Acid dosage and liquid solid ratio were varied.",
            "Metal recovery yield was reported for the residue feedstock.",
        ],
        start=1,
    ):
        path = tmp_path / f"development_{index}.txt"
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths


def reported_field(
    name: str,
    value: object,
    unit: str | None,
    quote: str,
) -> dict:
    return {
        "name": name,
        "value": value,
        "unit": unit,
        "basis": None,
        "status": "reported",
        "evidence": {
            "page": 1,
            "locator": "page 1",
            "table_or_figure": None,
            "quote": quote,
            "evidence_type": "text",
            "verified": False,
            "verification_note": None,
        },
    }


def test_task_agent_compiles_verified_model_ready_row(
    tmp_path: Path,
) -> None:
    paper = tmp_path / "paper.txt"
    paper.write_text(
        (
            "Copper slag was used as the waste feedstock. Acid leaching was "
            "performed at 80 °C. The metal recovery yield was 92%."
        ),
        encoding="utf-8",
    )
    document = ingest_document(paper)
    client = FakeTaskClient(
        {
            "document_id": document.document_id,
            "task_id": "metal_recovery_yield_v1",
            "records": [
                {
                    "record_id": "run_1",
                    "fields": [
                        reported_field(
                            "material_role",
                            "copper slag waste feedstock",
                            None,
                            "Copper slag was used as the waste feedstock.",
                        ),
                        reported_field(
                            "process_route",
                            "acid leaching",
                            None,
                            "Acid leaching was performed at 80 °C.",
                        ),
                        reported_field(
                            "temperature_c",
                            80,
                            "degC",
                            "Acid leaching was performed at 80 °C.",
                        ),
                        reported_field(
                            "target_recovery_fraction",
                            0.92,
                            "fraction",
                            "The metal recovery yield was 92%.",
                        ),
                    ],
                }
            ],
            "notes": [],
        }
    )
    result = run_task_conditioned_agent(
        paper,
        ROOT / "configs/task_specs/metal_recovery_yield_v1.json",
        tmp_path / "output",
        development_corpus_paths=development_texts(tmp_path),
        client=client,
    )
    assert result.status == "completed"
    assert result.extracted_record_count == 1
    assert result.model_ready_row_count == 1
    rows = (
        tmp_path / "output/model_ready_rows.json"
    ).read_text(encoding="utf-8")
    assert "target_recovery_fraction" in rows


def test_task_agent_abstains_when_target_quote_is_not_in_source(
    tmp_path: Path,
) -> None:
    paper = tmp_path / "paper.txt"
    paper.write_text(
        "Copper slag was used as the waste feedstock. Acid leaching was used.",
        encoding="utf-8",
    )
    document = ingest_document(paper)
    client = FakeTaskClient(
        {
            "document_id": document.document_id,
            "task_id": "metal_recovery_yield_v1",
            "records": [
                {
                    "record_id": "run_1",
                    "fields": [
                        reported_field(
                            "material_role",
                            "copper slag waste feedstock",
                            None,
                            "Copper slag was used as the waste feedstock.",
                        ),
                        reported_field(
                            "process_route",
                            "acid leaching",
                            None,
                            "Acid leaching was used.",
                        ),
                        reported_field(
                            "target_recovery_fraction",
                            0.92,
                            "fraction",
                            "The metal recovery yield was 92%.",
                        ),
                    ],
                }
            ],
            "notes": [],
        }
    )
    result = run_task_conditioned_agent(
        paper,
        ROOT / "configs/task_specs/metal_recovery_yield_v1.json",
        tmp_path / "output",
        development_corpus_paths=development_texts(tmp_path),
        client=client,
    )
    assert result.status == "abstained"
    assert result.model_ready_row_count == 0
    assert result.abstention_reason == "no_verified_model_ready_rows"


def test_task_agent_rejects_field_outside_compiled_schema(
    tmp_path: Path,
) -> None:
    paper = tmp_path / "paper.txt"
    paper.write_text("Metal recovery yield was 90%.", encoding="utf-8")
    document = ingest_document(paper)
    client = FakeTaskClient(
        {
            "document_id": document.document_id,
            "task_id": "metal_recovery_yield_v1",
            "records": [
                {
                    "record_id": "run_1",
                    "fields": [
                        reported_field(
                            "secret_domain_field",
                            123,
                            None,
                            "Metal recovery yield was 90%.",
                        )
                    ],
                }
            ],
            "notes": [],
        }
    )
    result = run_task_conditioned_agent(
        paper,
        ROOT / "configs/task_specs/metal_recovery_yield_v1.json",
        tmp_path / "output",
        development_corpus_paths=development_texts(tmp_path),
        client=client,
        max_retries=0,
    )
    assert result.status == "failed"
    assert result.abstention_reason == "structured_extraction_failed"


def test_task_unit_normalization_is_deterministic() -> None:
    assert canonicalize_task_value(92, "%", "fraction") == (0.92, None)
    assert canonicalize_task_value(62.5, "wt.%", "fraction") == (
        0.625,
        None,
    )
    assert canonicalize_task_value(35, "vol %", "fraction") == (
        0.35,
        None,
    )
    heating_rate, error = canonicalize_task_value(
        35,
        "°C/min",
        "K/s",
    )
    assert error is None
    assert heating_rate == pytest.approx(35 / 60)
    heating_rate, error = canonicalize_task_value(
        17,
        "°C min−1",
        "K/s",
    )
    assert error is None
    assert heating_rate == pytest.approx(17 / 60)
    loading, error = canonicalize_task_value(2.5, "g/L", "kg/m^3")
    assert error is None
    assert loading == pytest.approx(2.5)
    assert canonicalize_task_value(120, "min", "h") == (2.0, None)
    assert canonicalize_task_value(353.15, "K", "degC") == (
        80.0,
        None,
    )
    value, error = canonicalize_task_value(1, None, "fraction")
    assert value is None
    assert error == "source unit is missing"


def test_required_target_with_incomparable_unit_is_not_model_ready(
    tmp_path: Path,
) -> None:
    paper = tmp_path / "paper.txt"
    paper.write_text(
        (
            "Copper slag was used as the waste feedstock. Acid leaching was "
            "used. The metal recovery yield was 92%."
        ),
        encoding="utf-8",
    )
    document = ingest_document(paper)
    client = FakeTaskClient(
        {
            "document_id": document.document_id,
            "task_id": "metal_recovery_yield_v1",
            "records": [
                {
                    "record_id": "run_1",
                    "fields": [
                        reported_field(
                            "material_role",
                            "copper slag waste feedstock",
                            None,
                            "Copper slag was used as the waste feedstock.",
                        ),
                        reported_field(
                            "process_route",
                            "acid leaching",
                            None,
                            "Acid leaching was used.",
                        ),
                        reported_field(
                            "target_recovery_fraction",
                            92,
                            "mg/L",
                            "The metal recovery yield was 92%.",
                        ),
                    ],
                }
            ],
            "notes": [],
        }
    )
    result = run_task_conditioned_agent(
        paper,
        ROOT / "configs/task_specs/metal_recovery_yield_v1.json",
        tmp_path / "output",
        development_corpus_paths=development_texts(tmp_path),
        client=client,
    )
    assert result.status == "abstained"
    assert result.model_ready_row_count == 0
    assert any("cannot convert" in item for item in result.review_items)


def test_task_agent_can_use_hash_frozen_compiled_schema(
    tmp_path: Path,
) -> None:
    paper = tmp_path / "paper.txt"
    paper.write_text(
        (
            "Copper slag was used as the waste feedstock. Acid leaching was "
            "used. The metal recovery yield was 92%."
        ),
        encoding="utf-8",
    )
    document = ingest_document(paper)
    spec_path = ROOT / "configs/task_specs/metal_recovery_yield_v1.json"
    spec = load_task_spec(spec_path)
    compiled = compile_task_spec(
        spec,
        corpus_texts=[
            "Metal recovery and leaching temperature.",
            "Metal recovery and acid leaching time.",
            "Waste feedstock and metal recovery yield.",
        ],
    )
    compiled_path = tmp_path / "compiled_task.json"
    compiled_path.write_text(
        json.dumps(compiled.model_dump(mode="json")),
        encoding="utf-8",
    )
    client = FakeTaskClient(
        {
            "document_id": document.document_id,
            "task_id": "metal_recovery_yield_v1",
            "records": [
                {
                    "record_id": "run_1",
                    "fields": [
                        reported_field(
                            "material_role",
                            "copper slag waste feedstock",
                            None,
                            "Copper slag was used as the waste feedstock.",
                        ),
                        reported_field(
                            "process_route",
                            "acid leaching",
                            None,
                            "Acid leaching was used.",
                        ),
                        reported_field(
                            "target_recovery_fraction",
                            92,
                            "%",
                            "The metal recovery yield was 92%.",
                        ),
                    ],
                }
            ],
            "notes": [],
        }
    )
    result = run_task_conditioned_agent(
        paper,
        spec_path,
        tmp_path / "output",
        compiled_task_path=compiled_path,
        client=client,
    )
    assert result.status == "completed"
    compile_event = result.audit_log[0]
    assert compile_event["compiled_task_source"] == (
        "frozen_compiled_task"
    )
    assert compile_event["development_document_count"] == 0
