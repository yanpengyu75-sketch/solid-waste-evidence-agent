from __future__ import annotations

import copy
import json
from pathlib import Path

from solid_waste_lci_agent.generic_agent import run_generic_agent
from solid_waste_lci_agent.ingest import ingest_document


ROOT = Path(__file__).resolve().parents[1]


class FixtureClient:
    available = True
    mode = "fixture"
    model = "fixture-structured-model"

    def __init__(self, response: dict):
        self.response = response
        self.calls = 0

    def chat_json_schema(self, *args, **kwargs) -> dict:
        self.calls += 1
        return copy.deepcopy(self.response)


def evidence(
    quote: str,
    *,
    locator: str,
    evidence_type: str = "table",
) -> dict:
    return {
        "page": 1,
        "locator": locator,
        "table_or_figure": locator,
        "quote": quote,
        "evidence_type": evidence_type,
    }


def datum(
    name: str,
    value,
    unit: str | None,
    quote: str,
    locator: str,
    *,
    status: str = "reported",
    basis: str | None = None,
    evidence_type: str = "table",
) -> dict:
    return {
        "name": name,
        "value": value,
        "unit": unit,
        "basis": basis,
        "status": status,
        "evidence": evidence(
            quote,
            locator=locator,
            evidence_type=evidence_type,
        )
        if quote
        else {
            "page": None,
            "locator": locator,
            "table_or_figure": None,
            "quote": "",
            "evidence_type": "text",
        },
    }


def copper_response(document_id: str) -> dict:
    rows = [
        (
            "REF",
            "0, 360.0, 0.0, 180.0, 874.0, 964.0, 1.2",
            [0, 360, 0, 180, 874, 964, 1.2],
            "0, 28.16, 30.09",
            [28.16, 30.09],
            "0, 9.12, 2676.0, 19.59",
            [9.12, 2676, 19.59],
        ),
        (
            "CS10",
            "10, 324.0, 41.27, 180.0, 874.0, 964.0, 1.2",
            [10, 324, 41.27, 180, 874, 964, 1.2],
            "10, 27.04, 28.53",
            [27.04, 28.53],
            "10, 8.39, 2756.0, 18.85",
            [8.39, 2756, 18.85],
        ),
        (
            "CS20",
            "20, 288.0, 82.54, 180.0, 874.0, 964.0, 1.2",
            [20, 288, 82.54, 180, 874, 964, 1.2],
            "20, 22.64, 26.82",
            [22.64, 26.82],
            "20, 9.51, 2785.0, 20.97",
            [9.51, 2785, 20.97],
        ),
        (
            "CS30",
            "30, 252.0, 123.81, 180.0, 874.0, 964.0, 1.2",
            [30, 252, 123.81, 180, 874, 964, 1.2],
            "30, 17.21, 23.69",
            [17.21, 23.69],
            "30, 10.76, 2852.0, 23.7",
            [10.76, 2852, 23.7],
        ),
    ]
    records = []
    for record_id, mix_quote, mix, strength_quote, strength, durability_quote, durability in rows:
        names = [
            "replacement_pct",
            "cement_kg_m3",
            "waste_kg_m3",
            "water_kg_m3",
            "fine_aggregate_kg_m3",
            "coarse_aggregate_kg_m3",
            "superplasticizer_kg_m3",
        ]
        fields = [
            datum(
                name,
                value,
                "%" if name == "replacement_pct" else "kg/m3",
                mix_quote,
                "Table 3",
                basis="volume" if name == "replacement_pct" else None,
            )
            for name, value in zip(names, mix)
        ]
        fields.extend(
            [
                datum(
                    "compressive_strength_28d_mpa",
                    strength[0],
                    "MPa",
                    strength_quote,
                    "Figure 5",
                    evidence_type="figure_digitized",
                ),
                datum(
                    "late_age_compressive_strength_mpa",
                    strength[1],
                    "MPa",
                    strength_quote,
                    "Figure 5",
                    evidence_type="figure_digitized",
                ),
                datum(
                    "late_age_days",
                    118,
                    "days",
                    (
                        "Derived Figure 5 columns: "
                        "replacement_volume_pct, "
                        "compressive_strength_28d_mpa, "
                        "compressive_strength_118d_mpa. Values were "
                        "digitized from the publisher figure with "
                        "+/-0.15 MPa uncertainty."
                    ),
                    "Figure 5",
                    evidence_type="figure_digitized",
                ),
                datum(
                    "water_absorption_28d_pct",
                    durability[0],
                    "%",
                    durability_quote,
                    "Table 4",
                ),
                datum(
                    "apparent_density_28d_kg_m3",
                    durability[1],
                    "kg/m3",
                    durability_quote,
                    "Table 4",
                ),
                datum(
                    "permeable_voids_28d_pct",
                    durability[2],
                    "%",
                    durability_quote,
                    "Table 4",
                ),
            ]
        )
        records.append({"record_id": record_id, "fields": fields})
    method_quote = (
        "Method: Portland cement was replaced by copper slag at 0%, "
        "10%, 20% and 30% by volume. Copper slag was crushed and "
        "milled before use."
    )
    return {
        "document_id": document_id,
        "archetype": "material_substitution",
        "title": "Copper slag concrete",
        "source_id": "silva2023_fixture_model",
        "waste_names": ["copper slag"],
        "valorization_route": "cement substitution in concrete",
        "target_product": "concrete",
        "replaced_material": "Portland cement",
        "replacement_basis": "volume",
        "functional_unit": None,
        "records": records,
        "global_fields": [
            datum(
                "crushing_reported",
                True,
                None,
                method_quote,
                "Method",
                evidence_type="text",
            ),
            datum(
                "milling_reported",
                True,
                None,
                method_quote,
                "Method",
                evidence_type="text",
            ),
            datum(
                "processing_electricity_kwh_per_kg_waste",
                None,
                "kWh/kg",
                "",
                "not reported",
                status="not_reported",
            ),
            datum(
                "transport_distance_km",
                None,
                "km",
                "",
                "not reported",
                status="not_reported",
            ),
        ],
        "conflicts": [],
        "notes": [],
    }


def membrane_response(document_id: str) -> dict:
    formulation_rows = [
        (
            "GTCM-R3.63",
            "GTCM-R3.63, 3.63, 5.88, 5.88, 88.24, 5.0",
            [3.63, 5.88, 5.88, 88.24, 5.0],
            (
                "GTCM-R3.61, 1000, 2844.43, 909.66, "
                "2446.21, 2559.99"
            ),
            [2844.43, 909.66, 2446.21, 2559.99],
            99.1,
        ),
        (
            "GTCM-R2.05",
            "GTCM-R2.05, 2.05, 11.76, 11.76, 76.47, 5.0",
            [2.05, 11.76, 11.76, 76.47, 5.0],
            (
                "GTCM-R2.05, 1000, 2361.09, 558.47, "
                "2006.93, 2101.37"
            ),
            [2361.09, 558.47, 2006.93, 2101.37],
            98.0,
        ),
        (
            "GTCM-R1.51",
            "GTCM-R1.51, 1.51, 17.65, 17.65, 64.71, 5.0",
            [1.51, 17.65, 17.65, 64.71, 5.0],
            (
                "GTCM-R1.51, 1000, 2137.78, 246.6, "
                "1795.74, 1881.25"
            ),
            [2137.78, 246.6, 1795.74, 1881.25],
            98.0,
        ),
        (
            "GTCM-R1.24",
            "GTCM-R1.24, 1.24, 23.53, 23.53, 52.94, 5.0",
            [1.24, 23.53, 23.53, 52.94, 5.0],
            (
                "GTCM-R1.24, 1000, 1891.77, 79.99, "
                "1570.171, 1645.84"
            ),
            [1891.77, 79.99, 1570.171, 1645.84],
            98.0,
        ),
    ]
    rejection_quote = (
        "Section 3.5 rejection result: oil rejection stabilized above "
        "98% for all four membranes, and GTCM-R3.63 reached 99.1%."
    )
    records = []
    for code, formulation_quote, formulation, flux_quote, flux, rejection in formulation_rows:
        fields = [
            datum(
                "al2o3_sio2_molar_ratio",
                formulation[0],
                None,
                formulation_quote,
                "Table 1",
            ),
            datum(
                "gt_wt_pct",
                formulation[1],
                "wt%",
                formulation_quote,
                "Table 1",
            ),
            datum(
                "fa_wt_pct",
                formulation[2],
                "wt%",
                formulation_quote,
                "Table 1",
            ),
            datum(
                "ba_wt_pct",
                formulation[3],
                "wt%",
                formulation_quote,
                "Table 1",
            ),
            datum(
                "starch_phr",
                formulation[4],
                "phr",
                formulation_quote,
                "Table 1",
            ),
        ]
        for name, value in zip(
            [
                "initial_water_flux_l_m2_h",
                "steady_flux_l_m2_h",
                "physical_cleaned_flux_l_m2_h",
                "chemical_cleaned_flux_l_m2_h",
            ],
            flux,
        ):
            fields.append(
                datum(
                    name,
                    value,
                    "L/m2/h",
                    flux_quote,
                    "Table 3",
                )
            )
        fields.append(
            datum(
                "oil_rejection_lower_bound_pct",
                rejection,
                "%",
                rejection_quote,
                "Section 3.5",
                evidence_type="text",
            )
        )
        records.append({"record_id": code, "fields": fields})

    method_quote = (
        "Methods and conclusion: the oily-water feed is 200 mg/L at "
        "24 +/- 2 C and the transmembrane pressure is 1 bar."
    )
    frr_quote = (
        "Section 3.5 narrative: FRRphys is at least 82% and FRRchem "
        "is at least 90% across all membranes."
    )
    inventory_quote = (
        "Section 3.6 inventory parameters: support areal mass is "
        "4-5 kg/m2, firing energy is 0.55-0.83 kWh/kg, and the "
        "representative firing energy is 0.8 kWh/kg."
    )
    table_sentence = (
        "Table 3 fields: printed sample code, liquid concentration, "
        "J0, Js, Jp, Jc at 1300 C and 1 bar. Table 3 reports 1000 "
        "mg/L. Its first row is printed as GTCM-R3.61-1300C, whereas "
        "Table 1 and the surrounding text use GTCM-R3.63."
    )
    table1_quote = (
        "GTCM-R3.63, 3.63, 5.88, 5.88, 88.24, 5.0"
    )
    globals_ = [
        datum(
            "sintering_temperature_c",
            1300,
            "C",
            table_sentence,
            "Table 3",
        ),
        datum(
            "transmembrane_pressure_bar",
            1,
            "bar",
            method_quote,
            "Methods",
            evidence_type="text",
        ),
        datum(
            "methods_feed_concentration_mg_l",
            200,
            "mg/L",
            method_quote,
            "Methods",
            evidence_type="text",
        ),
        datum(
            "table_feed_concentration_mg_l",
            1000,
            "mg/L",
            table_sentence,
            "Table 3",
        ),
        datum(
            "table1_first_sample_code",
            "GTCM-R3.63",
            None,
            table1_quote,
            "Table 1",
        ),
        datum(
            "table3_first_sample_code",
            "GTCM-R3.61",
            None,
            table_sentence,
            "Table 3",
        ),
        datum(
            "narrative_chemical_frr_lower_bound_pct",
            90,
            "%",
            frr_quote,
            "Section 3.5",
            evidence_type="text",
        ),
        datum(
            "support_areal_mass_min_kg_m2",
            4,
            "kg/m2",
            inventory_quote,
            "Section 3.6",
            evidence_type="text",
        ),
        datum(
            "support_areal_mass_max_kg_m2",
            5,
            "kg/m2",
            inventory_quote,
            "Section 3.6",
            evidence_type="text",
        ),
        datum(
            "firing_energy_min_kwh_per_kg",
            0.55,
            "kWh/kg",
            inventory_quote,
            "Section 3.6",
            evidence_type="text",
        ),
        datum(
            "firing_energy_max_kwh_per_kg",
            0.83,
            "kWh/kg",
            inventory_quote,
            "Section 3.6",
            evidence_type="text",
        ),
        datum(
            "representative_firing_energy_kwh_per_kg",
            0.8,
            "kWh/kg",
            inventory_quote,
            "Section 3.6",
            evidence_type="text",
        ),
    ]
    return {
        "document_id": document_id,
        "archetype": "separation_membrane",
        "title": "Graphite-tailings ceramic membrane",
        "source_id": "li2026_fixture_model",
        "waste_names": ["graphite tailings", "fly ash"],
        "valorization_route": "sintered ceramic membrane production",
        "target_product": "ceramic membrane",
        "replaced_material": "bauxite",
        "replacement_basis": "mass",
        "functional_unit": None,
        "records": records,
        "global_fields": globals_,
        "conflicts": [],
        "notes": [],
    }


def test_ingest_pdf_retains_page_objects_and_hash() -> None:
    path = (
        ROOT
        / "data/raw/public_cases/copper_slag_performance_2023"
        / "silva2023_copper_slag_performance.pdf"
    )
    artifact = ingest_document(path)
    assert artifact.media_type == "application/pdf"
    assert len(artifact.pages) == 15
    assert artifact.sha256
    assert artifact.pages[0].page_number == 1


def test_same_entry_point_runs_material_substitution(tmp_path: Path) -> None:
    source = (
        ROOT
        / "data/raw/public_cases/copper_slag_performance_2023"
        / "case_text.txt"
    )
    document = ingest_document(source)
    client = FixtureClient(copper_response(document.document_id))
    result = run_generic_agent(
        source,
        tmp_path / "copper",
        client=client,
    )
    assert result.selected_archetype == "material_substitution"
    assert result.status == "needs_review"
    assert result.passport is not None
    assert len(result.passport.foreground_cases) == 4
    assert result.downstream is not None
    assert (
        result.downstream["decision"][
            "lowest_gwp_waste_route_performance_qualified"
        ]
        .endswith("_W10")
    )
    assert client.calls == 1
    assert (tmp_path / "copper" / "passport.json").exists()
    assert (tmp_path / "copper" / "downstream.json").exists()


def test_same_entry_point_runs_separation_membrane(
    tmp_path: Path,
) -> None:
    source = (
        ROOT
        / "data/raw/public_cases/graphite_tailings_membrane_2026"
        / "case_text.txt"
    )
    document = ingest_document(source)
    client = FixtureClient(membrane_response(document.document_id))
    result = run_generic_agent(
        source,
        tmp_path / "membrane",
        client=client,
    )
    assert result.selected_archetype == "separation_membrane"
    assert result.status == "needs_review"
    assert result.passport is not None
    assert len(result.passport.foreground_cases) == 4
    assert result.downstream is not None
    decision = result.downstream["decision"]
    assert decision["lowest_gwp_per_m2"].startswith("GTCM-R1.24")
    assert decision["lowest_gwp_per_m3_treated"].startswith(
        "GTCM-R3.63"
    )
    conflict_types = {
        conflict.conflict_type
        for conflict in result.passport.conflicts
    }
    assert conflict_types == {
        "feed_concentration",
        "sample_code",
        "chemical_frr",
    }


def test_missing_required_field_abstains(tmp_path: Path) -> None:
    source = (
        ROOT
        / "data/raw/public_cases/copper_slag_performance_2023"
        / "case_text.txt"
    )
    document = ingest_document(source)
    response = copper_response(document.document_id)
    target = response["records"][1]["fields"][1]
    target["value"] = None
    target["status"] = "not_reported"
    target["evidence"] = {
        "page": None,
        "locator": "not reported",
        "table_or_figure": None,
        "quote": "",
        "evidence_type": "text",
    }
    result = run_generic_agent(
        source,
        tmp_path / "missing",
        client=FixtureClient(response),
    )
    assert result.status == "abstained"
    assert result.passport is None
    assert result.downstream is None
    assert result.abstention is not None
    assert any(
        item.endswith(".cement_kg_m3")
        for item in result.abstention.missing_fields
    )


def test_unverified_required_quote_abstains(tmp_path: Path) -> None:
    source = (
        ROOT
        / "data/raw/public_cases/copper_slag_performance_2023"
        / "case_text.txt"
    )
    document = ingest_document(source)
    response = copper_response(document.document_id)
    response["records"][0]["fields"][0]["evidence"][
        "quote"
    ] = "this quote is not in the source"
    result = run_generic_agent(
        source,
        tmp_path / "bad_evidence",
        client=FixtureClient(response),
    )
    assert result.status == "abstained"
    assert result.abstention is not None
    assert result.review_items


def test_unsupported_process_abstains_without_model_call(
    tmp_path: Path,
) -> None:
    source = tmp_path / "unrelated.txt"
    source.write_text(
        "This paper studies municipal policy narratives without any "
        "foreground process inventory.",
        encoding="utf-8",
    )
    client = FixtureClient({})
    result = run_generic_agent(
        source,
        tmp_path / "unsupported",
        client=client,
    )
    assert result.status == "abstained"
    assert result.selected_archetype == "unsupported"
    assert client.calls == 0
    payload = json.loads(
        (tmp_path / "unsupported" / "run_result.json").read_text()
    )
    assert (
        payload["abstention"]["reason_code"]
        == "unsupported_process_archetype"
    )
