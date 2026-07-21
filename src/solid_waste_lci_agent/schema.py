from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional

@dataclass
class Evidence:
    source_id: str
    locator: str
    quote: str
    evidence_type: str = "text"

@dataclass
class ExtractedField:
    name: str
    value: Optional[float | str]
    unit: Optional[str]
    basis: Optional[str]
    evidence: List[Evidence] = field(default_factory=list)
    status: str = "reported"  # reported / not_reported / inferred / needs_review
    confidence: Optional[float] = None

@dataclass
class Material:
    name: str
    wet_mass_kg: float
    moisture_mass_fraction: float
    composition_mass_fraction: Dict[str, float]

@dataclass
class ProcessCase:
    case_id: str
    title: str
    source_id: str
    process_archetype: str
    functional_unit: str
    feedstock: Material
    additive_mass_kg: float
    electricity_kwh: float
    transport_tkm: float
    product_mass_kg: float
    product_composition_mass_fraction: Dict[str, float]
    evidence: List[Evidence] = field(default_factory=list)
    data_status: str = "demo_only"

@dataclass
class Flow:
    name: str
    amount: float
    unit: str
    direction: str  # input/output/emission
    compartment: Optional[str] = None
    source: Optional[str] = None

@dataclass
class ValidationResult:
    passed: bool
    mass_closure_error: float
    elemental_closure_error: Dict[str, float]
    issues: List[str] = field(default_factory=list)

@dataclass
class LCAResult:
    functional_unit: str
    impacts: Dict[str, float]
    hotspots: List[Dict[str, Any]]
    assumptions: List[str]

@dataclass
class WorkflowResult:
    method: str
    case_id: str
    extracted_fields: List[ExtractedField]
    validation: ValidationResult
    lca: Optional[LCAResult]
    audit_log: List[Dict[str, Any]] = field(default_factory=list)


@dataclass
class WasteValorizationPassport:
    passport_id: str
    source_id: str
    waste_name: str
    valorization_route: str
    target_product: str
    replaced_material: str
    replacement_basis: str
    functional_unit: str
    foreground_cases: List[Dict[str, Any]]
    material_properties: Dict[str, Any] = field(default_factory=dict)
    process_requirements: Dict[str, Any] = field(default_factory=dict)
    performance_observations: List[Dict[str, Any]] = field(
        default_factory=list
    )
    system_boundary: Dict[str, Any] = field(default_factory=dict)
    allocation: Dict[str, Any] = field(default_factory=dict)
    unresolved_fields: List[str] = field(default_factory=list)
    evidence: List[Evidence] = field(default_factory=list)
    data_status: str = "source_grounded"


def to_dict(obj):
    return asdict(obj)
