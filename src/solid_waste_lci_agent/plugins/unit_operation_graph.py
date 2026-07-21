from __future__ import annotations

import re
import json
from copy import deepcopy
from typing import Any

from solid_waste_lci_agent.generic_schema import (
    Abstention,
    CompiledPassport,
    EvidenceSpan,
    PluginResult,
    ProcessGraphExtraction,
)
from solid_waste_lci_agent.process_graph import evaluate_process_graph

from .base import ProcessPlugin


def _safe_identifier(value: str) -> str:
    return (
        re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_")
        or "SOURCE"
    )[:48].upper()


def _inline_json_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Inline Pydantic refs for structured-output providers without $ref."""
    schema = deepcopy(schema)
    definitions = schema.pop("$defs", {})

    def expand(value: Any) -> Any:
        if isinstance(value, list):
            return [expand(item) for item in value]
        if not isinstance(value, dict):
            return value
        if "$ref" in value:
            name = value["$ref"].rsplit("/", 1)[-1]
            replacement = deepcopy(definitions[name])
            replacement.update(
                {
                    key: item
                    for key, item in value.items()
                    if key != "$ref"
                }
            )
            return expand(replacement)
        cleaned = {
            key: expand(item)
            for key, item in value.items()
            if key not in {"title", "default"}
        }
        return cleaned

    return expand(schema)


def _blank_evidence() -> dict[str, Any]:
    return {
        "page": None,
        "locator": "not reported",
        "table_or_figure": None,
        "quote": "",
        "evidence_type": "text",
    }


def _normalize_evidence(value: Any) -> dict[str, Any]:
    if isinstance(value, list):
        value = value[0] if value else None
    if not isinstance(value, dict):
        return _blank_evidence()
    result = _blank_evidence()
    result.update(value)
    if result.get("quote") is None:
        result["quote"] = (
            value.get("verbatim")
            or value.get("text")
            or ""
        )
    elif not isinstance(result["quote"], str):
        result["quote"] = str(result["quote"])
    if not result.get("locator"):
        result["locator"] = "not reported"
    elif not isinstance(result["locator"], str):
        result["locator"] = str(result["locator"])
    if (
        result.get("table_or_figure") is not None
        and not isinstance(result["table_or_figure"], str)
    ):
        result["table_or_figure"] = str(
            result["table_or_figure"]
        )
    page = result.get("page")
    if isinstance(page, str) and page.strip().isdigit():
        result["page"] = int(page)
    elif not isinstance(page, int):
        result["page"] = None
    if result["evidence_type"] not in {
        "text",
        "table",
        "figure",
        "figure_digitized",
        "supplement",
    }:
        result["evidence_type"] = "text"
    return {
        "page": result["page"],
        "locator": result["locator"],
        "table_or_figure": result["table_or_figure"],
        "quote": result["quote"],
        "evidence_type": result["evidence_type"],
    }


def _normalize_quantity(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {
            "value": None,
            "unit": None,
            "status": "not_reported",
            "evidence": _blank_evidence(),
        }
    status = str(value.get("status") or "not_reported")
    status = status.casefold().replace(" ", "_")
    if status not in {"reported", "not_reported", "needs_review"}:
        status = "needs_review"
    return {
        "value": value.get("value"),
        "unit": value.get("unit"),
        "status": status,
        "evidence": _normalize_evidence(value.get("evidence")),
    }


def _normalize_graph_payload(raw: dict[str, Any]) -> dict[str, Any]:
    raw = deepcopy(raw)
    functional_unit = raw.get("functional_unit")
    if isinstance(functional_unit, dict):
        functional_unit = " ".join(
            str(item)
            for item in (
                functional_unit.get("value"),
                functional_unit.get("unit"),
            )
            if item is not None
        ) or None
    raw["functional_unit"] = functional_unit

    allocation = raw.get("allocation_mode")
    if isinstance(allocation, dict):
        allocation = allocation.get("value")
    normalized = str(allocation or "").casefold()
    if "cut" in normalized:
        allocation = "cut_off"
    elif "system" in normalized:
        allocation = "system_expansion_reported"
    elif "allocat" in normalized:
        allocation = "allocation_reported"
    elif normalized in {"not_reported", "needs_review"}:
        allocation = normalized
    else:
        allocation = "not_reported"
    raw["allocation_mode"] = allocation

    for flow in raw.get("flows") or []:
        flow["quantity"] = _normalize_quantity(flow.get("quantity"))
    for operation in raw.get("operations") or []:
        operation["evidence"] = _normalize_evidence(
            operation.get("evidence")
        )
        for name in (
            "electricity",
            "heat",
            "temperature",
            "duration",
        ):
            operation[name] = _normalize_quantity(
                operation.get(name)
            )
    for metric in raw.get("performance_metrics") or []:
        metric["quantity"] = _normalize_quantity(
            metric.get("quantity")
        )
        direction = str(metric.get("direction") or "").casefold()
        metric["direction"] = (
            "higher_is_better"
            if direction in {"maximize", "maximum", "higher", "high"}
            else "lower_is_better"
            if direction in {"minimize", "minimum", "lower", "low"}
            else direction
            if direction in {
                "higher_is_better",
                "lower_is_better",
                "target",
            }
            else "target"
        )

    conflicts = []
    for conflict in raw.get("conflicts") or []:
        if not isinstance(conflict, dict):
            continue
        conflict_type = str(
            conflict.get("conflict_type")
            or conflict.get("item")
            or conflict.get("issue")
            or "source_conflict"
        )
        evidence = conflict.get("evidence") or []
        if isinstance(evidence, dict):
            evidence = [evidence]
        conflicts.append(
            {
                "conflict_type": conflict_type,
                "field_name": str(
                    conflict.get("field_name") or conflict_type
                ),
                "values": conflict.get("values") or [],
                "evidence": [
                    _normalize_evidence(item) for item in evidence
                ],
                "resolution": (
                    conflict.get("resolution")
                    if conflict.get("resolution")
                    in {"unresolved", "not_a_conflict"}
                    else "unresolved"
                ),
            }
        )
    raw["conflicts"] = conflicts
    return raw


class UnitOperationGraphPlugin(ProcessPlugin):
    archetype = "unit_operation_graph"
    record_fields: dict[str, str] = {}
    global_fields: dict[str, str] = {}

    @property
    def extraction_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "graph_json": {"type": "string"},
            },
            "required": ["graph_json"],
            "additionalProperties": False,
        }

    def validate_extraction(self, raw: dict[str, Any]) -> Any:
        if "graph_json" in raw:
            raw = json.loads(raw["graph_json"])
        return ProcessGraphExtraction.model_validate(
            _normalize_graph_payload(raw)
        )

    def evidence_items(
        self,
        extraction: ProcessGraphExtraction,
    ) -> list[tuple[EvidenceSpan, str]]:
        items: list[tuple[EvidenceSpan, str]] = []
        for flow in extraction.flows:
            items.append(
                (flow.quantity.evidence, f"flow.{flow.flow_id}.quantity")
            )
        for operation in extraction.operations:
            items.append(
                (operation.evidence, f"operation.{operation.operation_id}")
            )
            for name in (
                "electricity",
                "heat",
                "temperature",
                "duration",
            ):
                quantity = getattr(operation, name)
                if quantity.status == "reported":
                    items.append(
                        (
                            quantity.evidence,
                            f"operation.{operation.operation_id}.{name}",
                        )
                    )
        for metric in extraction.performance_metrics:
            items.append(
                (
                    metric.quantity.evidence,
                    f"performance.{metric.name}",
                )
            )
        for conflict in extraction.conflicts:
            items.extend(
                (
                    evidence,
                    f"conflict.{conflict.conflict_type}.{index}",
                )
                for index, evidence in enumerate(conflict.evidence)
            )
        return items

    def semantic_review_items(
        self,
        extraction: ProcessGraphExtraction,
    ) -> list[str]:
        items = []
        for flow in extraction.flows:
            if flow.quantity.status == "needs_review":
                items.append(
                    f"model marked needs_review: flow.{flow.flow_id}"
                )
        for operation in extraction.operations:
            for name in (
                "electricity",
                "heat",
                "temperature",
                "duration",
            ):
                if getattr(operation, name).status == "needs_review":
                    items.append(
                        "model marked needs_review: "
                        f"operation.{operation.operation_id}.{name}"
                    )
        for conflict in extraction.conflicts:
            if conflict.resolution == "unresolved":
                items.append(
                    "unresolved source conflict: "
                    f"{conflict.conflict_type}/{conflict.field_name}"
                )
        return items

    def build_prompt(
        self,
        *,
        document_id: str,
        source_text: str,
    ) -> tuple[str, str]:
        system = (
            "Convert a solid-waste valorization paper into a source-grounded "
            "directed graph of reusable unit operations and flows. Do not "
            "invent yields, energy, transport, emissions, losses, allocation, "
            "or functional units. Every reported numerical quantity requires "
            "an exact quote, page and locator. Represent every mass loss or "
            "unrecovered fraction as an explicit loss or waste_output flow. "
            "Use not_reported with null when a quantity is absent. Do not "
            "search externally or use prior results."
        )
        user = f"""
DOCUMENT_ID: {document_id}
ARCHETYPE: unit_operation_graph

Build one connected process graph. Use only these operation types:
collection, transport, sorting, washing, size_reduction, mixing, separation,
drying, thermal_treatment, chemical_reaction, leaching_extraction,
biological_treatment, shaping, curing, use_phase, end_of_life, other.

Flow roles are waste_feed, input, intermediate, product, coproduct, emission,
waste_output and loss. External purchased materials must use role input and
should include a concise background_query_name suitable for an LCA database.
The main recovered or manufactured output must use role product. Preserve the
reported batch basis and units; do not normalize them yourself. Operations
must reference flow IDs. If energy is not numerically reported, use
not_reported rather than estimating from temperature or duration.

Return graph_json as a JSON-encoded string containing exactly these top-level
keys: document_id, archetype, title, source_id, waste_names,
valorization_route, target_product, functional_unit, allocation_mode, flows,
operations, performance_metrics, conflicts, notes.

Each flow contains flow_id, name, role, quantity, source_operation_id,
target_operation_id, background_query_name and geography. Each quantity
contains value, unit, status and evidence. Each operation contains
operation_id, name, operation_type, input_flow_ids, output_flow_ids,
electricity, heat, temperature, duration and evidence. Each evidence object
contains page, locator, table_or_figure, quote and evidence_type. Each
performance metric contains name, quantity and direction. Use null for absent
optional values and [] for absent arrays.

Exact encodings: functional_unit is a string; allocation_mode is one of
cut_off, allocation_reported, system_expansion_reported, not_reported or
needs_review; evidence is one object, not an array; evidence_type is one of
text, table, figure, figure_digitized or supplement; direction is one of
higher_is_better, lower_is_better or target. A not_reported quantity still
contains an evidence object with page null, empty quote and evidence_type text.
Conflicts use conflict_type, field_name, values, evidence and resolution.

SOURCE:
{source_text}
""".strip()
        return system, user

    def compile_and_run(
        self,
        extraction: ProcessGraphExtraction,
    ) -> PluginResult:
        evaluation = evaluate_process_graph(
            extraction,
            self.project_root
            / "data/background_databases/derived"
            / "ecoinvent_3_10_cumulative_lcia_index.sqlite",
        )
        evidence = {
            label: span
            for span, label in self.evidence_items(extraction)
        }
        graph = {
            "flows": [
                flow.model_dump(mode="json")
                for flow in extraction.flows
            ],
            "operations": [
                operation.model_dump(mode="json")
                for operation in extraction.operations
            ],
        }
        passport = CompiledPassport(
            passport_id=f"WVP_{_safe_identifier(extraction.source_id)}",
            document_id=extraction.document_id,
            source_id=extraction.source_id,
            archetype=self.archetype,
            waste_names=extraction.waste_names,
            valorization_route=(
                extraction.valorization_route
                or "solid-waste valorization process"
            ),
            target_product=(
                extraction.target_product or "reported product"
            ),
            replaced_material=None,
            replacement_basis="reported process-flow basis",
            functional_unit=(
                extraction.functional_unit
                or "reported product-flow quantity"
            ),
            foreground_cases=[graph],
            process_requirements={
                "operation_count": len(extraction.operations),
                "flow_count": len(extraction.flows),
                "mass_closure": evaluation.closure,
            },
            performance_observations=[
                metric.model_dump(mode="json")
                for metric in extraction.performance_metrics
            ],
            system_boundary={
                "type": "source-reported foreground process graph",
                "included_operations": [
                    operation.operation_id
                    for operation in extraction.operations
                ],
            },
            allocation={
                "mode": extraction.allocation_mode,
                "authority": "source only; no LLM-selected allocation",
            },
            unresolved_fields=list(evaluation.unresolved),
            conflicts=extraction.conflicts,
            field_evidence=evidence,
            data_status="source_grounded_unit_operation_graph",
        )
        downstream = {
            "engine": "generic_unit_operation_graph_v0.1",
            "mass_closure": evaluation.closure,
            "product_flow_id": evaluation.product_flow_id,
            "impacts_per_functional_output": (
                evaluation.impacts_per_functional_output
            ),
            "hotspots": evaluation.hotspots,
            "background_resolutions": {
                key: value.to_dict()
                for key, value in evaluation.background_resolutions.items()
            },
            "unresolved": list(evaluation.unresolved),
        }
        if evaluation.status != "completed":
            return PluginResult(
                status="needs_review",
                passport=passport,
                downstream=downstream,
                abstention=None,
                review_items=[
                    f"unresolved process-graph field: {item}"
                    for item in evaluation.unresolved
                ],
            )
        return PluginResult(
            status="completed",
            passport=passport,
            downstream=downstream,
            abstention=None,
            review_items=[],
        )
