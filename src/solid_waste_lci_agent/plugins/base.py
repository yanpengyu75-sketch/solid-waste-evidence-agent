from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.generic_schema import (
    EvidenceSpan,
    GenericPaperExtraction,
    PluginResult,
)


SCALAR_SCHEMA = {
    "type": [
        "number",
        "integer",
        "string",
        "boolean",
        "null",
    ]
}


def evidence_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "page": {"type": ["integer", "null"]},
            "locator": {"type": "string"},
            "table_or_figure": {"type": ["string", "null"]},
            "quote": {"type": "string"},
            "evidence_type": {
                "type": "string",
                "enum": [
                    "text",
                    "table",
                    "figure",
                    "figure_digitized",
                    "supplement",
                ],
            },
        },
        "required": [
            "page",
            "locator",
            "table_or_figure",
            "quote",
            "evidence_type",
        ],
        "additionalProperties": False,
    }


def datum_schema(field_names: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "name": {"type": "string", "enum": field_names},
            "value": SCALAR_SCHEMA,
            "unit": {"type": ["string", "null"]},
            "basis": {"type": ["string", "null"]},
            "status": {
                "type": "string",
                "enum": [
                    "reported",
                    "not_reported",
                    "needs_review",
                ],
            },
            "evidence": evidence_schema(),
        },
        "required": [
            "name",
            "value",
            "unit",
            "basis",
            "status",
            "evidence",
        ],
        "additionalProperties": False,
    }


def build_extraction_schema(
    *,
    archetype: str,
    record_fields: list[str],
    global_fields: list[str],
) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "document_id": {"type": "string"},
            "archetype": {
                "type": "string",
                "enum": [archetype],
            },
            "title": {"type": ["string", "null"]},
            "source_id": {"type": "string"},
            "waste_names": {
                "type": "array",
                "items": {"type": "string"},
            },
            "valorization_route": {"type": ["string", "null"]},
            "target_product": {"type": ["string", "null"]},
            "replaced_material": {"type": ["string", "null"]},
            "replacement_basis": {
                "type": "string",
                "enum": [
                    "mass",
                    "volume",
                    "not_reported",
                    "needs_review",
                ],
            },
            "functional_unit": {"type": ["string", "null"]},
            "records": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "record_id": {"type": "string"},
                        "fields": {
                            "type": "array",
                            "items": datum_schema(record_fields),
                        },
                    },
                    "required": ["record_id", "fields"],
                    "additionalProperties": False,
                },
            },
            "global_fields": {
                "type": "array",
                "items": datum_schema(global_fields),
            },
            "conflicts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "conflict_type": {"type": "string"},
                        "field_name": {"type": "string"},
                        "values": {
                            "type": "array",
                            "items": SCALAR_SCHEMA,
                        },
                        "evidence": {
                            "type": "array",
                            "items": evidence_schema(),
                        },
                        "resolution": {
                            "type": "string",
                            "enum": [
                                "unresolved",
                                "not_a_conflict",
                            ],
                        },
                    },
                    "required": [
                        "conflict_type",
                        "field_name",
                        "values",
                        "evidence",
                        "resolution",
                    ],
                    "additionalProperties": False,
                },
            },
            "notes": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
        "required": [
            "document_id",
            "archetype",
            "title",
            "source_id",
            "waste_names",
            "valorization_route",
            "target_product",
            "replaced_material",
            "replacement_basis",
            "functional_unit",
            "records",
            "global_fields",
            "conflicts",
            "notes",
        ],
        "additionalProperties": False,
    }


class ProcessPlugin(ABC):
    archetype: str
    record_fields: dict[str, str]
    global_fields: dict[str, str]

    def __init__(self, project_root: Path):
        self.project_root = project_root

    @property
    def extraction_schema(self) -> dict[str, Any]:
        return build_extraction_schema(
            archetype=self.archetype,
            record_fields=list(self.record_fields),
            global_fields=list(self.global_fields),
        )

    @abstractmethod
    def build_prompt(
        self,
        *,
        document_id: str,
        source_text: str,
    ) -> tuple[str, str]:
        raise NotImplementedError

    def validate_extraction(self, raw: dict[str, Any]) -> Any:
        return GenericPaperExtraction.model_validate(raw)

    def evidence_items(
        self,
        extraction: Any,
    ) -> list[tuple[EvidenceSpan, str]]:
        items: list[tuple[EvidenceSpan, str]] = []
        for record in extraction.records:
            items.extend(
                (datum.evidence, f"{record.record_id}.{datum.name}")
                for datum in record.fields
            )
        items.extend(
            (datum.evidence, f"global.{datum.name}")
            for datum in extraction.global_fields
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

    def semantic_review_items(self, extraction: Any) -> list[str]:
        items: list[str] = []
        for record in extraction.records:
            for datum in record.fields:
                if datum.status == "needs_review":
                    items.append(
                        "model marked needs_review: "
                        f"{record.record_id}.{datum.name}"
                    )
        for datum in extraction.global_fields:
            if datum.status == "needs_review":
                items.append(
                    f"model marked needs_review: global.{datum.name}"
                )
        for conflict in extraction.conflicts:
            if conflict.resolution == "unresolved":
                items.append(
                    "unresolved source conflict: "
                    f"{conflict.conflict_type}/{conflict.field_name}"
                )
        return items

    @abstractmethod
    def compile_and_run(
        self,
        extraction: GenericPaperExtraction,
    ) -> PluginResult:
        raise NotImplementedError


def is_reported_numeric(value: Any) -> bool:
    return (
        value.status in {"reported", "needs_review"}
        and value.evidence.verified
        and isinstance(value.value, (int, float))
        and not isinstance(value.value, bool)
    )


def canonical_unit(value: str | None) -> str:
    if value is None:
        return ""
    return (
        value.casefold()
        .replace(" ", "")
        .replace("·", "")
        .replace("−", "-")
        .replace("⁻", "-")
        .replace("³", "3")
        .replace("²", "2")
    )
