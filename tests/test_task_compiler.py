from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from solid_waste_lci_agent.task_compiler import (
    CorpusFieldProposal,
    TaskSpec,
    compile_task_spec,
    induce_corpus_field_proposals,
    load_task_spec,
)


ROOT = Path(__file__).resolve().parents[1]


def test_task_spec_rejects_undeclared_fields() -> None:
    payload = json.loads(
        (
            ROOT / "configs/task_specs/metal_recovery_yield_v1.json"
        ).read_text(encoding="utf-8")
    )
    payload["process_specific_plugin"] = "metal_leaching.py"
    with pytest.raises(ValidationError):
        TaskSpec.model_validate(payload)


def test_metal_recovery_compiler_uses_corpus_signals() -> None:
    spec = load_task_spec(
        ROOT / "configs/task_specs/metal_recovery_yield_v1.json"
    )
    corpus = [
        (
            "Copper recovery rate was measured after acid leaching. "
            "Temperature was 80 °C and the liquid solid ratio was 10 L/kg."
        ),
        (
            "Leaching efficiency was reported as a function of time and "
            "sulfuric acid concentration."
        ),
        (
            "The residue feedstock and chemical dosage were reported in "
            "Table 2 together with the metal recovery yield."
        ),
    ]
    compiled = compile_task_spec(spec, corpus_texts=corpus)
    assert compiled.status == "pilot_ready"
    assert compiled.formal_freeze_status == (
        "blocked_pending_corpus_audit"
    )
    required = {field.field_id for field in compiled.required_fields}
    optional = {field.field_id for field in compiled.optional_fields}
    assert "target_recovery_fraction" in required
    assert "temperature_c" in optional
    assert "duration_h" in optional
    assert "liquid_solid_ratio" in optional
    assert "reagent_consumption" in optional
    assert compiled.model_configuration["split_unit"] == "paper"
    assert compiled.model_configuration[
        "author_group_leakage_forbidden"
    ]


def test_new_unknown_target_needs_no_process_plugin() -> None:
    spec = TaskSpec.model_validate(
        {
            "task_id": "abrasion_loss_v1",
            "version": "1.0.0",
            "title": "Abrasion loss modelling",
            "question": (
                "Can literature data support prediction of abrasion loss "
                "for waste-derived products?"
            ),
            "target": {
                "name": "abrasion loss",
                "unit": "%",
                "output_type": "continuous",
                "direction": "lower_is_better",
            },
            "model_type": "tabular_prediction",
            "domain_terms": ["abrasion resistance"],
            "constraints": [],
        }
    )
    compiled = compile_task_spec(
        spec,
        corpus_texts=[
            "Abrasion loss was measured after curing time.",
            "Waste replacement and water content were reported.",
            "The abrasion resistance result appears in Table 3.",
        ],
    )
    target = [
        field
        for field in compiled.required_fields
        if field.role == "target"
    ][0]
    assert target.field_id == "target_abrasion_loss"
    assert target.canonical_unit == "%"
    assert compiled.status == "pilot_ready"


def test_compiler_does_not_freeze_schema_without_corpus() -> None:
    spec = load_task_spec(
        ROOT / "configs/task_specs/thermochemical_product_yield_v1.json"
    )
    compiled = compile_task_spec(spec)
    assert compiled.status == "needs_review"
    assert compiled.corpus_signal["development_document_count"] == 0
    assert compiled.review_items


def test_task_hash_and_schema_hash_are_deterministic() -> None:
    spec = load_task_spec(
        ROOT / "configs/task_specs/thermochemical_product_yield_v1.json"
    )
    texts = ["Temperature and residence time.", "Product yield.", "Feedstock."]
    first = compile_task_spec(spec, corpus_texts=texts)
    second = compile_task_spec(spec, corpus_texts=texts)
    assert first.task_spec_hash == second.task_spec_hash
    assert first.schema_hash == second.schema_hash


class FakeSchemaInductionClient:
    calls = 0

    def chat_json_schema(
        self,
        system: str,
        user: str,
        schema: dict,
        schema_name: str,
    ) -> dict:
        assert schema_name == "corpus_field_claims"
        call = self.calls
        self.calls += 1
        claims_by_document = [
            [
                {
                    "field_id": "heating_rate_c_min",
                    "label": "heating rate",
                    "role": "process",
                    "canonical_unit": "degC/min",
                    "aliases": "heating rate",
                    "quote": "heating rate was 10 °C/min",
                },
                {
                    "field_id": "invented_pressure",
                    "label": "invented pressure",
                    "role": "process",
                    "canonical_unit": "bar",
                    "aliases": "pressure",
                    "quote": "pressure was 50 bar",
                },
            ],
            [
                {
                    "field_id": "heating_rate_c_min",
                    "label": "heating rate",
                    "role": "process",
                    "canonical_unit": "degC/min",
                    "aliases": "heating rate",
                    "quote": "heating rate of 20 °C/min",
                },
            ],
            [
                {
                    "field_id": "invented_pressure",
                    "label": "invented pressure",
                    "role": "process",
                    "canonical_unit": "bar",
                    "aliases": "pressure",
                    "quote": "pressure was 60 bar",
                },
            ],
        ]
        return {"claims": claims_by_document[call]}


def test_model_induced_fields_require_multi_document_quote_support() -> None:
    spec = load_task_spec(
        ROOT / "configs/task_specs/thermochemical_product_yield_v1.json"
    )
    texts = [
        "The heating rate was 10 °C/min during pyrolysis.",
        "A heating rate of 20 °C/min was applied.",
        "Product yield was measured from waste plastic.",
    ]
    proposals = induce_corpus_field_proposals(
        spec,
        texts,
        client=FakeSchemaInductionClient(),
    )
    assert all(isinstance(item, CorpusFieldProposal) for item in proposals)
    compiled = compile_task_spec(
        spec,
        corpus_texts=texts,
        corpus_field_proposals=proposals,
    )
    optional = {field.field_id for field in compiled.optional_fields}
    assert "heating_rate_c_min" in optional
    assert "invented_pressure" not in optional
    audit = {
        item["field_id"]: item
        for item in compiled.corpus_signal["model_proposal_audit"]
    }
    assert audit["heating_rate_c_min"]["accepted"]
    assert not audit["invented_pressure"]["accepted"]
    assert "one_or_more_quotes_not_verified" in audit[
        "invented_pressure"
    ]["reasons"]


def test_schema_induction_compacts_page_marked_documents() -> None:
    spec = load_task_spec(
        ROOT / "configs/task_specs/thermochemical_product_yield_v1.json"
    )

    class CaptureClient(FakeSchemaInductionClient):
        captured_users: list[str]

        def __init__(self) -> None:
            self.calls = 0
            self.captured_users = []

        def chat_json_schema(
            self,
            system: str,
            user: str,
            schema: dict,
            schema_name: str,
        ) -> dict:
            self.captured_users.append(user)
            return super().chat_json_schema(
                system, user, schema, schema_name
            )

    client = CaptureClient()
    long_irrelevant = "background " * 2000
    texts = [
        (
            f"[PAGE 1]\n{long_irrelevant}\n"
            "[PAGE 2]\nheating rate was 10 °C/min and product yield."
        ),
        (
            f"[PAGE 1]\n{long_irrelevant}\n"
            "[PAGE 3]\nheating rate of 20 °C/min during pyrolysis."
        ),
        "[PAGE 1]\nproduct yield from waste plastic.",
    ]
    induce_corpus_field_proposals(
        spec,
        texts,
        client=client,
        max_chars_per_document=1_000,
    )
    captured = "\n".join(client.captured_users)
    assert "heating rate was 10 °C/min" in captured
    assert all(len(user) < 5_000 for user in client.captured_users)


def test_schema_induction_reuses_hash_checked_document_cache(
    tmp_path: Path,
) -> None:
    spec = load_task_spec(
        ROOT / "configs/task_specs/thermochemical_product_yield_v1.json"
    )
    texts = [
        "The heating rate was 10 °C/min during pyrolysis.",
        "A heating rate of 20 °C/min was applied.",
        "Product yield was measured from waste plastic.",
    ]
    first_client = FakeSchemaInductionClient()
    first_client.calls = 0
    first = induce_corpus_field_proposals(
        spec,
        texts,
        client=first_client,
        claim_cache_dir=tmp_path / "claims",
    )
    assert first_client.calls == 3

    class NoCallClient:
        model = "custom_model"

        def chat_json_schema(self, *args: object, **kwargs: object) -> dict:
            raise AssertionError("valid cached claims should be reused")

    second = induce_corpus_field_proposals(
        spec,
        texts,
        client=NoCallClient(),
        claim_cache_dir=tmp_path / "claims",
    )
    assert second == first
