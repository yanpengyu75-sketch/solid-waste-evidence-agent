from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from solid_waste_lci_agent.archetypes import classify_archetype
from solid_waste_lci_agent.background_resolver import (
    create_schema,
    normalize_name,
)
from solid_waste_lci_agent.generic_schema import (
    EvidenceSpan,
    GraphQuantity,
    PerformanceMetric,
    ProcessFlow,
    ProcessGraphExtraction,
    UnitOperation,
)
from solid_waste_lci_agent.process_graph import (
    evaluate_process_graph,
    operation_mass_closure,
)
from solid_waste_lci_agent.plugins.unit_operation_graph import (
    UnitOperationGraphPlugin,
)


def evidence(quote: str) -> EvidenceSpan:
    return EvidenceSpan(
        page=1,
        locator="fixture",
        table_or_figure="Table 1",
        quote=quote,
        evidence_type="table",
        verified=True,
    )


def quantity(
    value: float | None,
    unit: str | None,
    *,
    status: str = "reported",
) -> GraphQuantity:
    return GraphQuantity(
        value=value,
        unit=unit,
        status=status,
        evidence=evidence(f"{value} {unit}"),
    )


def graph(*, electricity: bool = True) -> ProcessGraphExtraction:
    return ProcessGraphExtraction(
        document_id="doc_fixture",
        archetype="unit_operation_graph",
        title="Fixture recovery process",
        source_id="fixture",
        waste_names=["industrial residue"],
        valorization_route="chemical conversion",
        target_product="recovered product",
        functional_unit="1 kg recovered product",
        allocation_mode="cut_off",
        flows=[
            ProcessFlow(
                flow_id="waste",
                name="industrial residue",
                role="waste_feed",
                quantity=quantity(0.8, "kg"),
                source_operation_id=None,
                target_operation_id="reaction",
                background_query_name=None,
                geography=None,
            ),
            ProcessFlow(
                flow_id="naoh",
                name="sodium hydroxide",
                role="input",
                quantity=quantity(0.2, "kg"),
                source_operation_id=None,
                target_operation_id="reaction",
                background_query_name="sodium hydroxide",
                geography="RoW",
            ),
            ProcessFlow(
                flow_id="product",
                name="recovered product",
                role="product",
                quantity=quantity(1.0, "kg"),
                source_operation_id="reaction",
                target_operation_id=None,
                background_query_name=None,
                geography=None,
            ),
        ],
        operations=[
            UnitOperation(
                operation_id="reaction",
                name="alkaline conversion",
                operation_type="chemical_reaction",
                input_flow_ids=["waste", "naoh"],
                output_flow_ids=["product"],
                electricity=(
                    quantity(0.1, "kWh")
                    if electricity
                    else quantity(
                        None, "kWh", status="not_reported"
                    )
                ),
                heat=quantity(None, "MJ", status="not_reported"),
                temperature=quantity(25, "C"),
                duration=quantity(1, "h"),
                evidence=evidence("alkaline conversion"),
            )
        ],
        performance_metrics=[
            PerformanceMetric(
                name="recovery_yield",
                quantity=quantity(90, "%"),
                direction="higher_is_better",
            )
        ],
        conflicts=[],
        notes=[],
    )


def make_index(path: Path) -> None:
    connection = sqlite3.connect(path)
    create_schema(connection)
    activities = [
        (
            1,
            "naoh",
            "market for sodium hydroxide, without water, in 50% solution state",
            "RoW",
            "sodium hydroxide, without water, in 50% solution state",
            "kg",
            1.0,
            normalize_name(
                "market for sodium hydroxide, without water, in 50% solution state"
            ),
            normalize_name(
                "sodium hydroxide, without water, in 50% solution state"
            ),
            1,
            0,
            0,
        ),
        (
            2,
            "electricity",
            "market group for electricity, medium voltage",
            "CN",
            "electricity, medium voltage",
            "kWh",
            1.0,
            normalize_name(
                "market group for electricity, medium voltage"
            ),
            normalize_name("electricity, medium voltage"),
            1,
            0,
            0,
        ),
    ]
    connection.executemany(
        "INSERT INTO activities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        activities,
    )
    for activity_id, base in [(1, 2.0), (2, 0.5)]:
        for impact in (
            "gwp100",
            "adp_fossil",
            "htp_inf",
            "adp_elements",
        ):
            connection.execute(
                "INSERT INTO impacts VALUES (?,?,?,?)",
                (activity_id, impact, base, "fixture"),
            )
    connection.commit()
    connection.close()


def test_generic_graph_mass_closes() -> None:
    closure = operation_mass_closure(graph())
    assert closure[0]["status"] == "closed"
    assert closure[0]["mass_closure_error"] == 0


def test_generic_graph_resolves_backgrounds_and_calculates(tmp_path: Path):
    index = tmp_path / "index.sqlite"
    make_index(index)
    result = evaluate_process_graph(graph(), index)
    assert result.status == "completed"
    assert result.impacts_per_functional_output is not None
    assert abs(
        result.impacts_per_functional_output["gwp100"] - 0.45
    ) < 1e-12
    assert result.hotspots["gwp100"] == "naoh"


def test_energy_intensive_operation_without_energy_requires_review(
    tmp_path: Path,
):
    index = tmp_path / "index.sqlite"
    make_index(index)
    result = evaluate_process_graph(
        graph(electricity=False), index
    )
    assert result.status == "needs_review"
    assert "operation.reaction.energy_inventory" in result.unresolved


def test_unknown_waste_process_uses_generic_graph_fallback() -> None:
    archetype, _ = classify_archetype(
        "Spent catalyst waste was washed, leached and separated for "
        "critical-metal recovery."
    )
    assert archetype == "unit_operation_graph"


def test_incidental_membrane_terms_do_not_capture_recycling_process() -> None:
    archetype, scores = classify_archetype(
        "Spent battery cathodes were recycled by flash thermal treatment, "
        "water washing, filtration and lithium recovery. A membrane was "
        "used only during analytical sample preparation."
    )
    assert scores["separation_membrane"] >= 4
    assert archetype == "unit_operation_graph"


def test_specialized_membrane_requires_positive_contract_evidence() -> None:
    archetype, _ = classify_archetype(
        "Graphite tailings were used to manufacture a ceramic membrane "
        "support. Membrane formulations were fired by sintering, and "
        "water flux, transmembrane pressure, oil rejection and flux "
        "recovery were reported."
    )
    assert archetype == "separation_membrane"


def test_incidental_concrete_term_does_not_override_generic_process() -> None:
    archetype, _ = classify_archetype(
        "Waste ash was washed and leached for metal recovery before the "
        "remaining residue was mentioned as a possible concrete input."
    )
    assert archetype == "unit_operation_graph"


def test_graph_transport_normalizes_nullable_evidence_fields() -> None:
    payload = graph().model_dump(mode="json")
    payload["flows"][0]["quantity"]["evidence"].update(
        {
            "page": "1",
            "locator": None,
            "quote": None,
            "verbatim": "0.8 kg industrial residue",
            "evidence_type": None,
        }
    )
    payload["operations"][0]["heat"]["evidence"].update(
        {
            "locator": None,
            "quote": None,
        }
    )
    payload["operations"][0]["evidence"].update(
        {
            "locator": None,
            "table_or_figure": 1,
        }
    )
    plugin = UnitOperationGraphPlugin(
        Path(__file__).resolve().parents[1]
    )
    extraction = plugin.validate_extraction(
        {"graph_json": json.dumps(payload)}
    )

    flow_evidence = extraction.flows[0].quantity.evidence
    assert flow_evidence.page == 1
    assert flow_evidence.locator == "not reported"
    assert flow_evidence.quote == "0.8 kg industrial residue"
    assert flow_evidence.evidence_type == "text"
    assert (
        extraction.operations[0].heat.evidence.locator
        == "not reported"
    )
    assert extraction.operations[0].heat.evidence.quote == ""
    assert (
        extraction.operations[0].evidence.table_or_figure
        == "1"
    )
