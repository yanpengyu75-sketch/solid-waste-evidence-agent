from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from solid_waste_lci_agent.cementitious_adapter import (
    GLOBAL_FIELD_DESCRIPTIONS,
    MIXTURE_FIELD_DESCRIPTIONS,
    _select_cementitious_source_text,
    cementitious_extraction_schema,
    normalize_cementitious_payload,
    run_cementitious_extraction,
    sanitize_model_source_text,
)
from solid_waste_lci_agent.generic_schema import DocumentArtifact


def evidence(quote: str) -> dict:
    return {
        "page": 1,
        "locator": "page 1",
        "table_or_figure": None,
        "quote": quote,
        "evidence_type": "text",
    }


def datum(
    name: str,
    value,
    unit: str | None,
    quote: str = "",
    *,
    status: str | None = None,
) -> dict:
    resolved = status or ("reported" if value is not None else "not_reported")
    return {
        "name": name,
        "value": value,
        "unit": unit,
        "basis": "as reported" if value is not None else None,
        "status": resolved,
        "evidence": evidence(quote),
    }


class FakeCementitiousClient:
    mode = "fake"
    model = "fake-cementitious"

    def chat_json_schema(self, system, user, schema, **kwargs):
        document_id = re.search(r"DOCUMENT_ID: ([^\n]+)", user).group(1)
        mix_quote = (
            "Mix M0 contained 400 kg/m3 cement, 200 kg/m3 water "
            "and 1800 kg/m3 aggregate."
        )
        strength_quote = "After 28 days, Mix M0 reached 42 MPa."
        fields = [
            datum(name, None, None)
            for name in MIXTURE_FIELD_DESCRIPTIONS
        ]
        globals_ = [
            datum(name, None, None)
            for name in GLOBAL_FIELD_DESCRIPTIONS
        ]
        return {
            "document_id": document_id,
            "adapter": "cementitious_materials_v1",
            "title": "Synthetic cementitious paper",
            "source_id": "synthetic_paper",
            "waste_names": ["copper slag"],
            "records": [
                {
                    "record_id": "M0",
                    "components": [
                        {
                            "raw_name": "cement",
                            "canonical_name": "cement",
                            "role": "cement",
                            "amount": 400,
                            "unit": "kg/m3",
                            "basis": "per cubic metre",
                            "status": "reported",
                            "evidence": evidence(mix_quote),
                        },
                        {
                            "raw_name": "water",
                            "canonical_name": "water",
                            "role": "water",
                            "amount": 200,
                            "unit": "kg/m3",
                            "basis": "per cubic metre",
                            "status": "reported",
                            "evidence": evidence(mix_quote),
                        },
                        {
                            "raw_name": "aggregate",
                            "canonical_name": "fine_aggregate",
                            "role": "fine_aggregate",
                            "amount": 1800,
                            "unit": "kg/m3",
                            "basis": "per cubic metre",
                            "status": "reported",
                            "evidence": evidence(mix_quote),
                        },
                    ],
                    "fields": fields,
                    "strength_observations": [
                        {
                            "age_days": datum(
                                "age_days",
                                28,
                                "days",
                                strength_quote,
                            ),
                            "compressive_strength_mpa": datum(
                                "compressive_strength_mpa",
                                42,
                                "MPa",
                                strength_quote,
                            ),
                        }
                    ],
                }
            ],
            "global_fields": globals_,
            "conflicts": [],
            "notes": [],
        }


def test_payload_normalizer_accepts_simple_numeric_component_strings() -> None:
    raw = {
        "records": [
            {
                "record_id": "M1",
                "components": [
                    {
                        "raw_name": "fly ash",
                        "canonical_name": "fly_ash",
                        "role": "supplementary_cementitious_material",
                        "amount": "35%",
                        "unit": None,
                        "status": "reported",
                    },
                    {
                        "raw_name": "activator blend",
                        "canonical_name": "other",
                        "role": "activator",
                        "amount": "85% 14M",
                        "unit": None,
                        "status": "reported",
                    },
                    {
                        "raw_name": "RCA",
                        "canonical_name": "coarse_aggregate",
                        "role": "waste_aggregate",
                        "amount": 120,
                        "unit": "kg/m3",
                        "status": "reported",
                    },
                ],
            }
        ],
        "notes": [],
    }
    normalized, notes = normalize_cementitious_payload(raw)
    components = normalized["records"][0]["components"]
    assert components[0]["amount"] == 35.0
    assert components[0]["unit"] == "%"
    assert components[1]["amount"] is None
    assert components[1]["status"] == "needs_review"
    assert components[2]["canonical_name"] == "recycled_concrete_aggregate"
    assert len(notes) == 3


def test_source_text_sanitizer_removes_embedded_nul() -> None:
    cleaned, count = sanitize_model_source_text("mix\x00table\x00strength")
    assert cleaned == "mix table strength"
    assert count == 2


def test_cementitious_source_selection_prioritizes_result_pages() -> None:
    document = DocumentArtifact.model_validate(
        {
            "document_id": "doc",
            "source_path": "paper.pdf",
            "source_name": "paper.pdf",
            "sha256": "a" * 64,
            "media_type": "application/pdf",
            "pages": [
                {
                    "page_number": 1,
                    "text": "Title and abstract.",
                    "char_count": 19,
                    "has_extractable_text": True,
                    "table_markers": [],
                    "figure_markers": [],
                },
                {
                    "page_number": 2,
                    "text": "Introduction " + ("background " * 20),
                    "char_count": 233,
                    "has_extractable_text": True,
                    "table_markers": [],
                    "figure_markers": [],
                },
                {
                    "page_number": 7,
                    "text": (
                        "Table 4 mix proportion kg/m3 curing 28-day "
                            "compressive strength."
                        ),
                    "char_count": 69,
                    "has_extractable_text": True,
                    "table_markers": ["Table 4"],
                    "figure_markers": [],
                },
            ],
            "char_count": 400,
            "scanned_pdf_suspected": False,
        }
    )
    selected, pages = _select_cementitious_source_text(
        document,
        max_chars=100,
    )
    assert 7 in pages
    assert "compressive strength" in selected


def test_cementitious_schema_exposes_adapter_and_records() -> None:
    schema = cementitious_extraction_schema()
    assert schema["properties"]["adapter"]["enum"] == [
        "cementitious_materials_v1"
    ]
    assert "records" in schema["required"]


def test_full_agent_compiles_verified_28d_row(tmp_path: Path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "Mix M0 contained 400 kg/m3 cement, 200 kg/m3 water "
        "and 1800 kg/m3 aggregate.\n"
        "After 28 days, Mix M0 reached 42 MPa.",
        encoding="utf-8",
    )
    output = tmp_path / "run"
    result = run_cementitious_extraction(
        source,
        output,
        method="full_agent",
        client=FakeCementitiousClient(),
    )
    assert result.status == "completed"
    assert result.extracted_record_count == 1
    assert result.compiled_row_count == 1
    assert result.model_ready_row_count == 1
    rows = json.loads((output / "dataset_rows.json").read_text())
    assert rows[0]["compressive_strength_28d_mpa"] == 42
    assert rows[0]["component_amounts_kg_m3"]["cement"] == 400
    extraction = json.loads((output / "extraction.json").read_text())
    assert extraction["records"][0]["components"][0]["evidence"]["verified"]


def test_full_agent_accepts_consistent_batch_mass_basis(
    tmp_path: Path,
) -> None:
    mix_quote = (
        "Mix B1 contained 400 g cement, 200 g water and 100 g red mud."
    )
    strength_quote = "After 28 days, Mix B1 reached 35 MPa."
    source = tmp_path / "batch.txt"
    source.write_text(
        f"{mix_quote}\n{strength_quote}",
        encoding="utf-8",
    )

    class BatchMassClient(FakeCementitiousClient):
        def chat_json_schema(self, system, user, schema, **kwargs):
            result = super().chat_json_schema(system, user, schema, **kwargs)
            result["source_id"] = "batch_paper"
            result["records"][0]["record_id"] = "B1"
            result["records"][0]["components"] = [
                {
                    "raw_name": name,
                    "canonical_name": canonical,
                    "role": role,
                    "amount": amount,
                    "unit": "g",
                    "basis": "per laboratory batch",
                    "status": "reported",
                    "evidence": evidence(mix_quote),
                }
                for name, canonical, role, amount in [
                    ("cement", "cement", "cement", 400),
                    ("water", "water", "water", 200),
                    ("red mud", "red_mud", "waste_binder", 100),
                ]
            ]
            observation = result["records"][0]["strength_observations"][0]
            observation["age_days"]["evidence"] = evidence(strength_quote)
            observation["compressive_strength_mpa"]["value"] = 35
            observation["compressive_strength_mpa"]["evidence"] = evidence(
                strength_quote
            )
            return result

    output = tmp_path / "batch_run"
    result = run_cementitious_extraction(
        source,
        output,
        method="full_agent",
        client=BatchMassClient(),
    )
    rows = json.loads((output / "dataset_rows.json").read_text())
    assert result.model_ready_row_count == 1
    assert rows[0]["component_basis"] == "batch_mass"
    assert rows[0]["component_amounts_kg_m3"] == {}
    assert rows[0]["component_mass_fractions"]["cement"] == pytest.approx(
        4 / 7
    )
    assert rows[0]["component_mass_fractions"]["red_mud"] == pytest.approx(
        1 / 7
    )


def test_full_agent_accepts_complete_mass_percent_with_liquid_ratio(
    tmp_path: Path,
) -> None:
    mix_quote = (
        "The dry blend contained 80 wt% metakaolin, 15 wt% red mud "
        "and 5 wt% calcium hydroxide."
    )
    ratio_quote = "The liquid-to-binder mass ratio was 0.70."
    strength_quote = "At 28 days, Mix P1 reached 44 MPa."
    source = tmp_path / "percent.txt"
    source.write_text(
        "\n".join([mix_quote, ratio_quote, strength_quote]),
        encoding="utf-8",
    )

    class PercentClient(FakeCementitiousClient):
        def chat_json_schema(self, system, user, schema, **kwargs):
            result = super().chat_json_schema(system, user, schema, **kwargs)
            result["records"][0]["record_id"] = "P1"
            result["records"][0]["components"] = [
                {
                    "raw_name": name,
                    "canonical_name": canonical,
                    "role": role,
                    "amount": amount,
                    "unit": "wt%",
                    "basis": "complete dry blend",
                    "status": "reported",
                    "evidence": evidence(mix_quote),
                }
                for name, canonical, role, amount in [
                    (
                        "metakaolin",
                        "metakaolin",
                        "supplementary_cementitious_material",
                        80,
                    ),
                    ("red mud", "red_mud", "waste_binder", 15),
                    (
                        "calcium hydroxide",
                        "calcium_hydroxide",
                        "other",
                        5,
                    ),
                ]
            ]
            fields = result["records"][0]["fields"]
            liquid = next(
                item
                for item in fields
                if item["name"] == "liquid_binder_ratio"
            )
            liquid.update(
                {
                    "value": 0.70,
                    "unit": "mass ratio",
                    "basis": "liquid/binder",
                    "status": "reported",
                    "evidence": evidence(ratio_quote),
                }
            )
            observation = result["records"][0]["strength_observations"][0]
            observation["age_days"]["evidence"] = evidence(strength_quote)
            observation["compressive_strength_mpa"]["value"] = 44
            observation["compressive_strength_mpa"]["evidence"] = evidence(
                strength_quote
            )
            return result

    output = tmp_path / "percent_run"
    result = run_cementitious_extraction(
        source,
        output,
        method="full_agent",
        client=PercentClient(),
    )
    rows = json.loads((output / "dataset_rows.json").read_text())
    assert result.model_ready_row_count == 1
    assert rows[0]["component_basis"] == "reported_mass_percent"
    assert rows[0]["liquid_binder_ratio"] == 0.70
    assert rows[0]["component_mass_fractions"]["metakaolin"] == 0.8
    assert rows[0]["component_reported_dosages"] == {}


def test_partial_percentage_is_retained_as_reported_dosage(
    tmp_path: Path,
) -> None:
    mix_quote = (
        "Mix D1 contained 400 g cement, 200 g water, 100 g red mud "
        "and 1% basalt fiber by binder mass."
    )
    strength_quote = "After 28 days, Mix D1 reached 38 MPa."
    source = tmp_path / "dosage.txt"
    source.write_text(
        f"{mix_quote}\n{strength_quote}",
        encoding="utf-8",
    )

    class DosageClient(FakeCementitiousClient):
        def chat_json_schema(self, system, user, schema, **kwargs):
            result = super().chat_json_schema(system, user, schema, **kwargs)
            result["records"][0]["record_id"] = "D1"
            result["records"][0]["components"] = [
                {
                    "raw_name": name,
                    "canonical_name": canonical,
                    "role": role,
                    "amount": amount,
                    "unit": unit,
                    "basis": basis,
                    "status": "reported",
                    "evidence": evidence(mix_quote),
                }
                for name, canonical, role, amount, unit, basis in [
                    (
                        "cement",
                        "cement",
                        "cement",
                        400,
                        "g",
                        "per laboratory batch",
                    ),
                    (
                        "water",
                        "water",
                        "water",
                        200,
                        "g",
                        "per laboratory batch",
                    ),
                    (
                        "red mud",
                        "red_mud",
                        "waste_binder",
                        100,
                        "g",
                        "per laboratory batch",
                    ),
                    (
                        "basalt fiber",
                        "fiber",
                        "fiber",
                        1,
                        "%",
                        "binder mass",
                    ),
                ]
            ]
            observation = result["records"][0]["strength_observations"][0]
            observation["age_days"]["evidence"] = evidence(strength_quote)
            observation["compressive_strength_mpa"].update(
                {
                    "value": 38,
                    "evidence": evidence(strength_quote),
                }
            )
            return result

    output = tmp_path / "dosage_run"
    result = run_cementitious_extraction(
        source,
        output,
        method="full_agent",
        client=DosageClient(),
    )
    rows = json.loads((output / "dataset_rows.json").read_text())
    assert result.model_ready_row_count == 1
    assert rows[0]["component_reported_dosages"]["fiber"] == 0.01
    assert rows[0]["component_dosage_bases"]["fiber"] == "binder mass"


def test_design_strength_is_not_compiled_as_measured_result(
    tmp_path: Path,
) -> None:
    design_quote = (
        "The target design strength at 28 days was 42 MPa."
    )
    source = tmp_path / "design.txt"
    source.write_text(
        "Mix M0 contained 400 kg/m3 cement, 200 kg/m3 water "
        f"and 1800 kg/m3 aggregate.\n{design_quote}",
        encoding="utf-8",
    )

    class DesignStrengthClient(FakeCementitiousClient):
        def chat_json_schema(self, system, user, schema, **kwargs):
            result = super().chat_json_schema(system, user, schema, **kwargs)
            observation = result["records"][0]["strength_observations"][0]
            observation["age_days"]["evidence"] = evidence(design_quote)
            observation["compressive_strength_mpa"]["evidence"] = evidence(
                design_quote
            )
            return result

    result = run_cementitious_extraction(
        source,
        tmp_path / "design_run",
        method="full_agent",
        client=DesignStrengthClient(),
    )
    assert result.status == "abstained"
    assert result.model_ready_row_count == 0
    assert any(
        "target, grade or relative change" in item
        for item in result.review_items
    )


def test_conflicting_targets_for_identical_features_are_not_model_ready(
    tmp_path: Path,
) -> None:
    source = tmp_path / "collision.txt"
    source.write_text(
        "Mix M0 contained 400 kg/m3 cement, 200 kg/m3 water "
        "and 1800 kg/m3 aggregate.\n"
        "After 28 days, Mix M0 reached 42 MPa.\n"
        "After 28 days, Mix M1 reached 35 MPa.",
        encoding="utf-8",
    )

    class CollisionClient(FakeCementitiousClient):
        def chat_json_schema(self, system, user, schema, **kwargs):
            result = super().chat_json_schema(system, user, schema, **kwargs)
            second = json.loads(json.dumps(result["records"][0]))
            second["record_id"] = "M1"
            second["strength_observations"][0][
                "compressive_strength_mpa"
            ].update(
                {
                    "value": 35,
                    "evidence": evidence(
                        "After 28 days, Mix M1 reached 35 MPa."
                    ),
                }
            )
            second["strength_observations"][0]["age_days"][
                "evidence"
            ] = evidence("After 28 days, Mix M1 reached 35 MPa.")
            result["records"].append(second)
            return result

    result = run_cementitious_extraction(
        source,
        tmp_path / "collision_run",
        method="full_agent",
        client=CollisionClient(),
    )
    assert result.compiled_row_count == 2
    assert result.model_ready_row_count == 0
    assert any(
        "conflicting targets for identical engineering features" in item
        for item in result.review_items
    )


def test_non_28d_observation_abstains(tmp_path: Path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "Mix M0 contained 400 kg/m3 cement, 200 kg/m3 water "
        "and 1800 kg/m3 aggregate.\n"
        "After 28 days, Mix M0 reached 42 MPa.",
        encoding="utf-8",
    )

    class SevenDayClient(FakeCementitiousClient):
        def chat_json_schema(self, system, user, schema, **kwargs):
            result = super().chat_json_schema(system, user, schema, **kwargs)
            result["records"][0]["strength_observations"][0][
                "age_days"
            ]["value"] = 7
            return result

    result = run_cementitious_extraction(
        source,
        tmp_path / "run",
        method="schema_only_llm",
        client=SevenDayClient(),
    )
    assert result.status == "abstained"
    assert result.abstention_reason == "no_28d_strength_records_compiled"


def test_runtime_rejects_gold_path(tmp_path: Path) -> None:
    source = tmp_path / "gold" / "paper.txt"
    source.parent.mkdir()
    source.write_text("not used", encoding="utf-8")
    with pytest.raises(ValueError, match="cannot read Gold"):
        run_cementitious_extraction(
            source,
            tmp_path / "run",
            method="full_agent",
            client=FakeCementitiousClient(),
        )


def test_runtime_rejects_symlink_into_gold(tmp_path: Path) -> None:
    gold = tmp_path / "gold" / "paper.txt"
    gold.parent.mkdir()
    gold.write_text("not used", encoding="utf-8")
    linked = tmp_path / "paper.txt"
    linked.symlink_to(gold)
    with pytest.raises(ValueError, match="cannot read Gold"):
        run_cementitious_extraction(
            linked,
            tmp_path / "run",
            method="full_agent",
            client=FakeCementitiousClient(),
        )
