from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .background_profiles import COMMON_SPECS, IMPACT_KEYS
from .background_resolver import (
    BackgroundFactorResolver,
    BackgroundQuery,
    Resolution,
    normalize_name,
    normalize_unit,
)
from .generic_schema import GraphQuantity, ProcessGraphExtraction


MASS_TO_KG = {
    "kg": 1.0,
    "g": 0.001,
    "mg": 0.000001,
    "metric ton": 1000.0,
    "tonne": 1000.0,
    "t": 1000.0,
}
ENERGY_INTENSIVE_OPERATIONS = {
    "size_reduction",
    "drying",
    "thermal_treatment",
    "chemical_reaction",
    "leaching_extraction",
    "biological_treatment",
    "shaping",
    "curing",
}


def _reported(quantity: GraphQuantity) -> bool:
    return (
        quantity.status == "reported"
        and quantity.value is not None
        and quantity.evidence.verified
    )


def _mass_kg(quantity: GraphQuantity) -> float | None:
    if not _reported(quantity):
        return None
    unit = normalize_unit(quantity.unit)
    factor = MASS_TO_KG.get(unit)
    if factor is None:
        return None
    return float(quantity.value) * factor


def _scaled_amount(
    quantity: GraphQuantity,
    selected_unit: str,
) -> float | None:
    if not _reported(quantity):
        return None
    source_unit = normalize_unit(quantity.unit)
    target_unit = normalize_unit(selected_unit)
    if source_unit == target_unit:
        return float(quantity.value)
    source_mass = MASS_TO_KG.get(source_unit)
    target_mass = MASS_TO_KG.get(target_unit)
    if source_mass is not None and target_mass is not None:
        return float(quantity.value) * source_mass / target_mass
    return None


def operation_mass_closure(
    extraction: ProcessGraphExtraction,
) -> list[dict[str, Any]]:
    flows = {flow.flow_id: flow for flow in extraction.flows}
    results = []
    for operation in extraction.operations:
        inputs = [
            _mass_kg(flows[flow_id].quantity)
            for flow_id in operation.input_flow_ids
            if flow_id in flows
        ]
        outputs = [
            _mass_kg(flows[flow_id].quantity)
            for flow_id in operation.output_flow_ids
            if flow_id in flows
        ]
        complete = bool(inputs and outputs) and all(
            value is not None for value in [*inputs, *outputs]
        )
        if not complete:
            results.append(
                {
                    "operation_id": operation.operation_id,
                    "status": "not_evaluable",
                    "mass_closure_error": None,
                }
            )
            continue
        input_mass = sum(value for value in inputs if value is not None)
        output_mass = sum(value for value in outputs if value is not None)
        error = (
            abs(input_mass - output_mass) / input_mass
            if input_mass > 0
            else None
        )
        results.append(
            {
                "operation_id": operation.operation_id,
                "status": (
                    "closed"
                    if error is not None and error <= 0.01
                    else "failed"
                ),
                "input_mass_kg": input_mass,
                "output_mass_kg": output_mass,
                "mass_closure_error": error,
            }
        )
    return results


def _known_query(name: str, unit: str | None) -> BackgroundQuery | None:
    normalized = normalize_name(name)
    aliases = {
        "electricity": "electricity_kgco2e_per_kwh",
        "electricity medium voltage": "electricity_kgco2e_per_kwh",
        "tap water": "water_kgco2e_per_kg",
        "water": "water_kgco2e_per_kg",
        "cement portland": "portland_cement_kgco2e_per_kg",
        "portland cement": "portland_cement_kgco2e_per_kg",
        "sodium hydroxide": "sodium_hydroxide_kgco2e_per_kg",
        "naoh": "sodium_hydroxide_kgco2e_per_kg",
        "sodium silicate": "sodium_silicate_kgco2e_per_kg",
    }
    factor_key = aliases.get(normalized)
    if factor_key is None:
        return None
    query = COMMON_SPECS[factor_key].query
    if unit and normalize_unit(unit) != normalize_unit(query.unit):
        return BackgroundQuery(
            name=query.name,
            unit=unit,
            geographies=query.geographies,
            role=query.role,
            activity_name_hint=query.activity_name_hint,
            reference_product_hint=query.reference_product_hint,
        )
    return query


def resolve_graph_backgrounds(
    extraction: ProcessGraphExtraction,
    index_path: str | Path,
) -> tuple[
    dict[str, Resolution],
    dict[str, dict[str, float]],
    list[str],
]:
    resolver = BackgroundFactorResolver(index_path)
    resolutions: dict[str, Resolution] = {}
    contributions = {impact: {} for impact in IMPACT_KEYS}
    unresolved: list[str] = []
    for flow in extraction.flows:
        if flow.role != "input":
            continue
        if not _reported(flow.quantity):
            unresolved.append(f"flow.{flow.flow_id}.quantity")
            continue
        query_name = flow.background_query_name or flow.name
        query = _known_query(query_name, flow.quantity.unit)
        if query is None:
            geographies = tuple(
                item
                for item in (
                    flow.geography,
                    "CN",
                    "RoW",
                    "GLO",
                )
                if item
            )
            query = BackgroundQuery(
                name=query_name,
                unit=flow.quantity.unit,
                geographies=geographies,
                role="product",
            )
        resolution = resolver.resolve(query)
        resolutions[flow.flow_id] = resolution
        if (
            resolution.status != "auto_selected"
            or resolution.selected is None
        ):
            unresolved.append(f"flow.{flow.flow_id}.background")
            continue
        amount = _scaled_amount(
            flow.quantity, resolution.selected.unit
        )
        if amount is None:
            unresolved.append(f"flow.{flow.flow_id}.unit_conversion")
            continue
        for impact in IMPACT_KEYS:
            factor = resolution.selected.impacts.get(impact)
            if factor is None:
                unresolved.append(
                    f"flow.{flow.flow_id}.impact.{impact}"
                )
                continue
            contributions[impact][flow.flow_id] = amount * factor

    electricity_query = COMMON_SPECS[
        "electricity_kgco2e_per_kwh"
    ].query
    electricity_resolution: Resolution | None = None
    for operation in extraction.operations:
        if _reported(operation.electricity):
            if electricity_resolution is None:
                electricity_resolution = resolver.resolve(
                    electricity_query
                )
                resolutions["operation_electricity"] = (
                    electricity_resolution
                )
            if (
                electricity_resolution.status != "auto_selected"
                or electricity_resolution.selected is None
            ):
                unresolved.append(
                    f"operation.{operation.operation_id}.electricity.background"
                )
            else:
                value = _scaled_amount(
                    operation.electricity,
                    electricity_resolution.selected.unit,
                )
                if value is None:
                    unresolved.append(
                        f"operation.{operation.operation_id}.electricity.unit"
                    )
                else:
                    for impact in IMPACT_KEYS:
                        contributions[impact][
                            f"{operation.operation_id}.electricity"
                        ] = (
                            value
                            * electricity_resolution.selected.impacts[
                                impact
                            ]
                        )
        if _reported(operation.heat):
            unresolved.append(
                f"operation.{operation.operation_id}.heat_source"
            )
        if (
            operation.operation_type in ENERGY_INTENSIVE_OPERATIONS
            and not _reported(operation.electricity)
            and not _reported(operation.heat)
        ):
            unresolved.append(
                f"operation.{operation.operation_id}.energy_inventory"
            )
    return resolutions, contributions, sorted(set(unresolved))


@dataclass(frozen=True)
class GraphEvaluation:
    status: str
    closure: list[dict[str, Any]]
    product_flow_id: str | None
    impacts_per_functional_output: dict[str, float] | None
    hotspots: dict[str, str] | None
    background_resolutions: dict[str, Resolution]
    unresolved: tuple[str, ...]


def evaluate_process_graph(
    extraction: ProcessGraphExtraction,
    index_path: str | Path,
) -> GraphEvaluation:
    closure = operation_mass_closure(extraction)
    unresolved = [
        f"operation.{row['operation_id']}.mass_closure"
        for row in closure
        if row["status"] != "closed"
    ]
    products = [
        flow
        for flow in extraction.flows
        if flow.role == "product" and _reported(flow.quantity)
    ]
    product = products[0] if len(products) == 1 else None
    if product is None:
        unresolved.append("exactly_one_reported_product_flow")
    resolutions, contributions, background_unresolved = (
        resolve_graph_backgrounds(extraction, index_path)
    )
    unresolved.extend(background_unresolved)
    if extraction.allocation_mode in {
        "not_reported",
        "needs_review",
    } and any(
        flow.role == "coproduct" for flow in extraction.flows
    ):
        unresolved.append("coproduct_allocation")
    unresolved = sorted(set(unresolved))
    impacts = None
    hotspots = None
    if product is not None and not unresolved:
        product_amount = float(product.quantity.value)
        if product_amount <= 0:
            unresolved.append("positive_product_quantity")
        else:
            impacts = {
                impact: sum(rows.values()) / product_amount
                for impact, rows in contributions.items()
            }
            hotspots = {
                impact: max(rows, key=rows.get)
                for impact, rows in contributions.items()
                if rows
            }
    return GraphEvaluation(
        status="completed" if not unresolved else "needs_review",
        closure=closure,
        product_flow_id=product.flow_id if product else None,
        impacts_per_functional_output=impacts,
        hotspots=hotspots,
        background_resolutions=resolutions,
        unresolved=tuple(unresolved),
    )
