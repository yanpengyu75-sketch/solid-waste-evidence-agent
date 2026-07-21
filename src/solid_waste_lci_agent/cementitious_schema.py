from __future__ import annotations

from typing import Literal

from pydantic import Field

from .generic_schema import EvidenceSpan, ExtractedDatum, SourceConflict, StrictModel


ComponentRole = Literal[
    "cement",
    "supplementary_cementitious_material",
    "waste_binder",
    "fine_aggregate",
    "coarse_aggregate",
    "waste_aggregate",
    "water",
    "activator",
    "admixture",
    "fiber",
    "other",
]


class CementitiousComponent(StrictModel):
    raw_name: str
    canonical_name: str
    role: ComponentRole
    amount: float | None
    unit: str | None
    basis: str | None
    status: Literal["reported", "not_reported", "needs_review"]
    evidence: EvidenceSpan


class StrengthObservation(StrictModel):
    age_days: ExtractedDatum
    compressive_strength_mpa: ExtractedDatum


class CementitiousMixtureRecord(StrictModel):
    record_id: str
    components: list[CementitiousComponent]
    fields: list[ExtractedDatum]
    strength_observations: list[StrengthObservation]

    def field_map(self) -> dict[str, ExtractedDatum]:
        return {field.name: field for field in self.fields}


class CementitiousPaperExtraction(StrictModel):
    document_id: str
    adapter: Literal["cementitious_materials_v1"]
    title: str | None
    source_id: str
    waste_names: list[str]
    records: list[CementitiousMixtureRecord]
    global_fields: list[ExtractedDatum]
    conflicts: list[SourceConflict]
    notes: list[str]


class CementitiousDatasetRow(StrictModel):
    paper_id: str
    record_id: str
    target_age_days: float
    compressive_strength_28d_mpa: float
    component_amounts_kg_m3: dict[str, float]
    component_mass_fractions: dict[str, float] = Field(
        default_factory=dict
    )
    component_reported_dosages: dict[str, float] = Field(
        default_factory=dict
    )
    component_dosage_bases: dict[str, str] = Field(
        default_factory=dict
    )
    component_basis: str | None = None
    component_roles: dict[str, str]
    water_binder_ratio: float | None
    liquid_binder_ratio: float | None
    activator_modulus: float | None
    activator_concentration_mol_l: float | None
    curing_temperature_c: float | None
    curing_regime: str | None
    relative_humidity_pct: float | None
    specimen_geometry: str | None
    test_standard: str | None
    source_evidence: dict[str, EvidenceSpan]
    model_ready: bool
    review_items: list[str] = Field(default_factory=list)


class CementitiousRunResult(StrictModel):
    run_id: str
    method: Literal["direct_llm", "schema_only_llm", "full_agent"]
    status: Literal["completed", "needs_review", "abstained", "failed"]
    document_id: str
    model_mode: str
    model_id: str
    extraction_path: str | None
    dataset_rows_path: str | None
    extracted_record_count: int
    compiled_row_count: int
    model_ready_row_count: int
    review_items: list[str]
    abstention_reason: str | None
    audit_log: list[dict]
