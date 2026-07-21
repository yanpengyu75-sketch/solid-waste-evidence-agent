from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


FieldStatus = Literal[
    "reported",
    "not_reported",
    "needs_review",
]
RunStatus = Literal[
    "completed",
    "needs_review",
    "abstained",
    "failed",
]
EvidenceType = Literal[
    "text",
    "table",
    "figure",
    "figure_digitized",
    "supplement",
]
GraphFieldStatus = Literal["reported", "not_reported", "needs_review"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DocumentPage(StrictModel):
    page_number: int = Field(ge=1)
    text: str
    char_count: int = Field(ge=0)
    has_extractable_text: bool
    table_markers: list[str]
    figure_markers: list[str]


class DocumentArtifact(StrictModel):
    document_id: str
    source_path: str
    source_name: str
    media_type: Literal["application/pdf", "text/plain"]
    sha256: str
    pages: list[DocumentPage]
    char_count: int = Field(ge=0)
    scanned_pdf_suspected: bool

    @property
    def source_text(self) -> str:
        return "\n\n".join(
            f"[PAGE {page.page_number}]\n{page.text}"
            for page in self.pages
        )


class EvidenceSpan(StrictModel):
    page: int | None
    locator: str
    table_or_figure: str | None
    quote: str
    evidence_type: EvidenceType
    verified: bool = False
    verification_note: str | None = None


class ExtractedDatum(StrictModel):
    name: str
    value: float | int | str | bool | None
    unit: str | None
    basis: str | None
    status: FieldStatus
    evidence: EvidenceSpan


class ExtractedRecord(StrictModel):
    record_id: str
    fields: list[ExtractedDatum]

    def field_map(self) -> dict[str, ExtractedDatum]:
        return {field.name: field for field in self.fields}


class SourceConflict(StrictModel):
    conflict_type: str
    field_name: str
    values: list[float | int | str | bool | None]
    evidence: list[EvidenceSpan]
    resolution: Literal["unresolved", "not_a_conflict"]


class GraphQuantity(StrictModel):
    value: float | None
    unit: str | None
    status: GraphFieldStatus
    evidence: EvidenceSpan


class ProcessFlow(StrictModel):
    flow_id: str
    name: str
    role: Literal[
        "waste_feed",
        "input",
        "intermediate",
        "product",
        "coproduct",
        "emission",
        "waste_output",
        "loss",
    ]
    quantity: GraphQuantity
    source_operation_id: str | None
    target_operation_id: str | None
    background_query_name: str | None
    geography: str | None


class UnitOperation(StrictModel):
    operation_id: str
    name: str
    operation_type: Literal[
        "collection",
        "transport",
        "sorting",
        "washing",
        "size_reduction",
        "mixing",
        "separation",
        "drying",
        "thermal_treatment",
        "chemical_reaction",
        "leaching_extraction",
        "biological_treatment",
        "shaping",
        "curing",
        "use_phase",
        "end_of_life",
        "other",
    ]
    input_flow_ids: list[str]
    output_flow_ids: list[str]
    electricity: GraphQuantity
    heat: GraphQuantity
    temperature: GraphQuantity
    duration: GraphQuantity
    evidence: EvidenceSpan


class PerformanceMetric(StrictModel):
    name: str
    quantity: GraphQuantity
    direction: Literal["higher_is_better", "lower_is_better", "target"]


class ProcessGraphExtraction(StrictModel):
    document_id: str
    archetype: Literal["unit_operation_graph"]
    title: str | None
    source_id: str
    waste_names: list[str]
    valorization_route: str | None
    target_product: str | None
    functional_unit: str | None
    allocation_mode: Literal[
        "cut_off",
        "allocation_reported",
        "system_expansion_reported",
        "not_reported",
        "needs_review",
    ]
    flows: list[ProcessFlow]
    operations: list[UnitOperation]
    performance_metrics: list[PerformanceMetric]
    conflicts: list[SourceConflict]
    notes: list[str]


class GenericPaperExtraction(StrictModel):
    document_id: str
    archetype: str
    title: str | None
    source_id: str
    waste_names: list[str]
    valorization_route: str | None
    target_product: str | None
    replaced_material: str | None
    replacement_basis: Literal[
        "mass",
        "volume",
        "not_reported",
        "needs_review",
    ]
    functional_unit: str | None
    records: list[ExtractedRecord]
    global_fields: list[ExtractedDatum]
    conflicts: list[SourceConflict]
    notes: list[str]

    def global_field_map(self) -> dict[str, ExtractedDatum]:
        return {field.name: field for field in self.global_fields}


class CompiledPassport(StrictModel):
    passport_id: str
    document_id: str
    source_id: str
    archetype: str
    waste_names: list[str]
    valorization_route: str
    target_product: str
    replaced_material: str | None
    replacement_basis: str
    functional_unit: str
    foreground_cases: list[dict[str, Any]]
    process_requirements: dict[str, Any]
    performance_observations: list[dict[str, Any]]
    system_boundary: dict[str, Any]
    allocation: dict[str, Any]
    unresolved_fields: list[str]
    conflicts: list[SourceConflict]
    field_evidence: dict[str, EvidenceSpan]
    data_status: str


class Abstention(StrictModel):
    stage: str
    reason_code: str
    message: str
    missing_fields: list[str] = Field(default_factory=list)
    review_items: list[str] = Field(default_factory=list)


class PluginResult(StrictModel):
    status: RunStatus
    passport: CompiledPassport | None
    downstream: dict[str, Any] | None
    abstention: Abstention | None
    review_items: list[str]


class AgentRunResult(StrictModel):
    run_id: str
    status: RunStatus
    document: DocumentArtifact
    selected_archetype: str
    extraction: GenericPaperExtraction | ProcessGraphExtraction | None
    passport: CompiledPassport | None
    downstream: dict[str, Any] | None
    abstention: Abstention | None
    review_items: list[str]
    audit_log: list[dict[str, Any]]
    model_mode: str
    model_id: str
    created_at_utc: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
