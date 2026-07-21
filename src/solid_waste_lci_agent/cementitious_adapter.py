from __future__ import annotations

import copy
import csv
import json
import re
import uuid
from pathlib import Path
from typing import Any, Iterable

from pydantic import ValidationError

from .cementitious_schema import (
    CementitiousDatasetRow,
    CementitiousPaperExtraction,
    CementitiousRunResult,
)
from .generic_schema import DocumentArtifact, EvidenceSpan
from .ingest import ingest_document, verify_quote
from .llm_client import LLMClient
from .plugins.base import SCALAR_SCHEMA, datum_schema, evidence_schema


ADAPTER = "cementitious_materials_v1"
METHODS = {"direct_llm", "schema_only_llm", "full_agent"}

MIXTURE_FIELD_DESCRIPTIONS = {
    "water_binder_ratio": "reported water-to-binder mass ratio",
    "liquid_binder_ratio": "reported total liquid-to-binder mass ratio",
    "activator_modulus": "reported sodium-silicate or activator modulus",
    "activator_concentration_mol_l": "reported activator molarity",
    "curing_temperature_c": "curing temperature",
    "curing_regime": "sealed, water, ambient, steam, oven or other regime",
    "relative_humidity_pct": "curing relative humidity",
    "specimen_geometry": "cube/cylinder dimensions used for strength",
    "test_standard": "reported compressive-strength test standard",
}

GLOBAL_FIELD_DESCRIPTIONS = {
    "product_type": "paste, mortar, concrete or other cementitious product",
    "binder_system": "Portland, blended, alkali-activated or other binder",
    "waste_preprocessing": "reported drying, grinding, calcination or treatment",
    "mixing_method": "reported mixture preparation procedure",
}

CANONICAL_COMPONENTS = [
    "cement",
    "fly_ash",
    "ground_granulated_blast_furnace_slag",
    "silica_fume",
    "metakaolin",
    "coal_gangue",
    "red_mud",
    "rice_husk_ash",
    "sewage_sludge_ash",
    "bottom_ash",
    "municipal_solid_waste_incineration_ash",
    "copper_slag",
    "steel_slag",
    "mine_tailings",
    "recycled_concrete_aggregate",
    "waste_glass",
    "waste_plastic",
    "waste_rubber",
    "phosphogypsum",
    "water",
    "fine_aggregate",
    "coarse_aggregate",
    "sodium_hydroxide",
    "sodium_silicate",
    "calcium_hydroxide",
    "superplasticizer",
    "fiber",
    "other",
]


def assert_runtime_source_is_not_gold(path: str | Path) -> None:
    source = Path(path)
    resolved = source.resolve(strict=False)
    if any(part.casefold() == "gold" for part in resolved.parts):
        raise ValueError("runtime extraction cannot read Gold paths")
    lowered = resolved.as_posix().casefold()
    if any(token in lowered for token in ("gold.json", "_gold.")):
        raise ValueError("runtime extraction cannot read Gold paths")


def _component_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "raw_name": {"type": "string"},
            "canonical_name": {
                "type": "string",
                "enum": CANONICAL_COMPONENTS,
            },
            "role": {
                "type": "string",
                "enum": [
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
                ],
            },
            "amount": SCALAR_SCHEMA,
            "unit": {"type": ["string", "null"]},
            "basis": {"type": ["string", "null"]},
            "status": {
                "type": "string",
                "enum": ["reported", "not_reported", "needs_review"],
            },
            "evidence": evidence_schema(),
        },
        "required": [
            "raw_name",
            "canonical_name",
            "role",
            "amount",
            "unit",
            "basis",
            "status",
            "evidence",
        ],
        "additionalProperties": False,
    }


def _conflict_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "conflict_type": {"type": "string"},
            "field_name": {"type": "string"},
            "values": {"type": "array", "items": SCALAR_SCHEMA},
            "evidence": {
                "type": "array",
                "items": evidence_schema(),
            },
            "resolution": {
                "type": "string",
                "enum": ["unresolved", "not_a_conflict"],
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
    }


def cementitious_extraction_schema() -> dict[str, Any]:
    mixture_fields = list(MIXTURE_FIELD_DESCRIPTIONS)
    global_fields = list(GLOBAL_FIELD_DESCRIPTIONS)
    strength_observation = {
        "type": "object",
        "properties": {
            "age_days": datum_schema(["age_days"]),
            "compressive_strength_mpa": datum_schema(
                ["compressive_strength_mpa"]
            ),
        },
        "required": ["age_days", "compressive_strength_mpa"],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "document_id": {"type": "string"},
            "adapter": {"type": "string", "enum": [ADAPTER]},
            "title": {"type": ["string", "null"]},
            "source_id": {"type": "string"},
            "waste_names": {
                "type": "array",
                "items": {"type": "string"},
            },
            "records": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "record_id": {"type": "string"},
                        "components": {
                            "type": "array",
                            "items": _component_schema(),
                        },
                        "fields": {
                            "type": "array",
                            "items": datum_schema(mixture_fields),
                        },
                        "strength_observations": {
                            "type": "array",
                            "items": strength_observation,
                        },
                    },
                    "required": [
                        "record_id",
                        "components",
                        "fields",
                        "strength_observations",
                    ],
                    "additionalProperties": False,
                },
            },
            "global_fields": {
                "type": "array",
                "items": datum_schema(global_fields),
            },
            "conflicts": {
                "type": "array",
                "items": _conflict_schema(),
            },
            "notes": {"type": "array", "items": {"type": "string"}},
        },
        "required": [
            "document_id",
            "adapter",
            "title",
            "source_id",
            "waste_names",
            "records",
            "global_fields",
            "conflicts",
            "notes",
        ],
        "additionalProperties": False,
    }


def _prompt(
    *,
    method: str,
    document_id: str,
    source_text: str,
) -> tuple[str, str]:
    field_lines = "\n".join(
        f"- {name}: {description}"
        for name, description in MIXTURE_FIELD_DESCRIPTIONS.items()
    )
    global_lines = "\n".join(
        f"- {name}: {description}"
        for name, description in GLOBAL_FIELD_DESCRIPTIONS.items()
    )
    if method == "direct_llm":
        system = (
            "Extract the requested concrete or cementitious mixture data from "
            "the supplied paper. Return the requested JSON structure."
        )
        method_rules = (
            "Use the source as supplied. Fill the target fields and mixture "
            "rows directly; do not perform a separate validation pass."
        )
    elif method == "schema_only_llm":
        system = (
            "Extract source-reported cementitious mixture and compressive "
            "strength data into the exact schema. Do not use external files."
        )
        method_rules = (
            "Use null and not_reported for absent values. Preserve the units "
            "and basis as written. Return one record for each recoverable "
            "mixture."
        )
    else:
        system = (
            "You are a source-grounded scientific data extractor. Never infer "
            "an unreported numeric value. Every reported value must have the "
            "page, table/figure identifier when available, and a verbatim "
            "source quote. Use needs_review for ambiguous basis, merged table "
            "headers, conflicting values or figure-only values that were not "
            "digitized. Do not calculate missing mixture quantities."
        )
        method_rules = (
            "Extract only mixtures with an explicitly reported 28-day or "
            "4-week measured experimental compressive-strength value. Exclude "
            "target design strengths, strength classes or grades, nominal or "
            "characteristic strengths, literature values, and percentage "
            "improvements. Do not return other ages and do not relabel or "
            "interpolate a non-28-day observation. Preserve batch, kg/m3 and "
            "complete mass-percentage formulations exactly. Report a partial "
            "replacement or fiber dosage as a percentage with its denominator "
            "in basis; do not pretend it is a complete formulation. Map "
            "component names to the closest canonical name but retain the raw "
            "source name."
        )
    user = f"""
DOCUMENT_ID: {document_id}
ADAPTER: {ADAPTER}
METHOD: {method}

{method_rules}

For each mixture, include all components reported in its mixture table.
Use each mixture field exactly once:
{field_lines}

Use each global field exactly once:
{global_lines}

Age must use days, strength MPa, temperature degC, relative humidity %, and
component quantities must retain their reported unit and basis. Put only the
numeric magnitude in amount/value; put %, kg/m3, mol/L and similar text in the
unit field. If one cell contains several values that cannot be separated
unambiguously, use null and needs_review rather than returning a compound
string. A table row may support several values, but each value still needs its
own evidence object.

SOURCE:
{source_text}
""".strip()
    return system, user


def _model_attr(client: Any, name: str, fallback: str) -> str:
    value = getattr(client, name, fallback)
    return str(value() if callable(value) else value)


def _simple_numeric_value(value: Any) -> tuple[float | None, str | None]:
    if isinstance(value, bool):
        return None, None
    if isinstance(value, (int, float)):
        return float(value), None
    if not isinstance(value, str):
        return None, None
    text = (
        value.strip()
        .replace(",", "")
        .replace("−", "-")
        .replace("–", "-")
    )
    match = re.fullmatch(
        r"[≈~<>≤≥]?\s*(-?\d+(?:\.\d+)?)\s*"
        r"(%|wt%|mass%|kg/m3|kg\s*m-?3|g|kg|mg)?",
        text,
        flags=re.IGNORECASE,
    )
    if not match:
        return None, None
    return float(match.group(1)), match.group(2)


def normalize_cementitious_payload(
    raw: dict[str, Any],
) -> tuple[dict[str, Any], list[str]]:
    normalized = copy.deepcopy(raw)
    notes: list[str] = []
    for record in normalized.get("records") or []:
        record_id = str(record.get("record_id") or "unknown")
        for component in record.get("components") or []:
            canonical = _canonical_component_identity(component)
            if canonical and canonical != component.get("canonical_name"):
                component["canonical_name"] = canonical
                notes.append(
                    f"{record_id}.{component.get('raw_name', 'component')}: "
                    f"canonical component normalized to {canonical}"
                )
            amount = component.get("amount")
            if not isinstance(amount, str):
                continue
            numeric, detected_unit = _simple_numeric_value(amount)
            if numeric is None:
                component["amount"] = None
                component["status"] = "needs_review"
                notes.append(
                    f"{record_id}.{component.get('raw_name', 'component')}: "
                    "compound or non-numeric component amount normalized to "
                    "needs_review"
                )
                continue
            component["amount"] = numeric
            if not component.get("unit") and detected_unit:
                component["unit"] = detected_unit
            notes.append(
                f"{record_id}.{component.get('raw_name', 'component')}: "
                "numeric component amount normalized"
            )
    if notes:
        normalized.setdefault("notes", []).extend(notes)
    return normalized, notes


def sanitize_model_source_text(value: str) -> tuple[str, int]:
    nul_count = value.count("\x00")
    if nul_count:
        value = value.replace("\x00", " ")
    return value, nul_count


def _canonical_component_identity(
    component: dict[str, Any],
) -> str | None:
    raw = str(component.get("raw_name") or "").casefold().strip()
    role = str(component.get("role") or "").casefold().strip()
    compact = re.sub(r"[^a-z0-9]+", " ", raw).strip()
    if re.search(r"\b(recycled concrete aggregate|rca)\b", compact):
        return "recycled_concrete_aggregate"
    if re.search(r"\b(natural coarse aggregate|nca)\b", compact):
        return "coarse_aggregate"
    if re.search(r"\bmetakaolin\b|\bmk\b", compact):
        return "metakaolin"
    if re.search(r"\bred mud\b|\brm\b", compact):
        return "red_mud"
    if re.search(r"\b(sewage sludge ash|mssa|ssa)\b", compact):
        return "sewage_sludge_ash"
    if re.search(r"\b(bottom ash|ba)\b", compact):
        return "bottom_ash"
    if re.search(r"\b(rice husk ash|rha)\b", compact):
        return "rice_husk_ash"
    if re.search(r"\b(ground granulated blast furnace slag|ggbfs)\b", compact):
        return "ground_granulated_blast_furnace_slag"
    if compact in {"fa", "fine aggregate"} and role == "fine_aggregate":
        return "fine_aggregate"
    if compact in {"fa", "fly ash"} and role in {
        "supplementary_cementitious_material",
        "waste_binder",
    }:
        return "fly_ash"
    return None


def _write_json(path: Path, value: Any) -> None:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    elif isinstance(value, list):
        value = [
            item.model_dump(mode="json")
            if hasattr(item, "model_dump")
            else item
            for item in value
        ]
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _iter_evidence(
    extraction: CementitiousPaperExtraction,
) -> Iterable[tuple[EvidenceSpan, str]]:
    for record in extraction.records:
        for component in record.components:
            if component.status != "not_reported":
                yield component.evidence, (
                    f"{record.record_id}.component.{component.raw_name}"
                )
        for field in record.fields:
            if field.status != "not_reported":
                yield field.evidence, f"{record.record_id}.{field.name}"
        for index, observation in enumerate(record.strength_observations):
            if observation.age_days.status != "not_reported":
                yield (
                    observation.age_days.evidence,
                    f"{record.record_id}.strength[{index}].age_days",
                )
            if observation.compressive_strength_mpa.status != "not_reported":
                yield (
                    observation.compressive_strength_mpa.evidence,
                    f"{record.record_id}.strength[{index}].value",
                )
    for field in extraction.global_fields:
        if field.status != "not_reported":
            yield field.evidence, f"global.{field.name}"
    for conflict in extraction.conflicts:
        for index, evidence in enumerate(conflict.evidence):
            yield evidence, f"conflict.{conflict.field_name}.{index}"


def verify_extraction_evidence(
    extraction: CementitiousPaperExtraction,
    document: DocumentArtifact,
) -> list[str]:
    issues = []
    for evidence, label in _iter_evidence(extraction):
        if not evidence.quote.strip():
            evidence.verified = False
            evidence.verification_note = "no quote supplied"
        else:
            verified, note = verify_quote(
                document,
                page=evidence.page,
                quote=evidence.quote,
            )
            evidence.verified = verified
            evidence.verification_note = note
        if not evidence.verified:
            issues.append(f"unverified evidence: {label}")
    return issues


def _canonical_unit(unit: str | None) -> str:
    if unit is None:
        return ""
    return (
        unit.casefold()
        .replace(" ", "")
        .replace("·", "")
        .replace("−", "-")
        .replace("⁻", "-")
        .replace("³", "3")
    )


def _feature_token(value: str) -> str:
    token = re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_")
    token = re.sub(r"^\d+(?:_\d+)?_", "", token)
    return token or "unspecified"


def _component_feature_key(component: Any) -> str:
    canonical = str(component.canonical_name)
    if canonical != "other":
        return canonical
    return f"other__{_feature_token(str(component.raw_name))}"


def _percentage_unit(unit: str | None) -> bool:
    return _canonical_unit(unit) in {
        "%",
        "pct",
        "percent",
        "mass%",
        "mass/%",
        "wt%",
        "wt/%",
        "w%",
        "w/%",
        "weight%",
        "weightpercent",
        "vol%",
        "volume%",
    }


def _reported_strength_is_experimental(observation: Any) -> bool:
    quote = (
        observation.compressive_strength_mpa.evidence.quote
        or observation.age_days.evidence.quote
        or ""
    ).casefold()
    exclusion_markers = (
        "target strength",
        "targeted",
        "strength class",
        "concrete class",
        "characteristic strength",
        "nominal strength",
        "design strength",
        "minimum cube compressive strength grade",
        "improvement in compressive strength",
        "increase in compressive strength",
        "decrease in compressive strength",
    )
    return not any(marker in quote for marker in exclusion_markers)


def _reported_numeric(datum: Any, *, require_verified: bool) -> float | None:
    if datum.status != "reported":
        return None
    if require_verified and not datum.evidence.verified:
        return None
    if not isinstance(datum.value, (int, float)) or isinstance(
        datum.value, bool
    ):
        return None
    return float(datum.value)


def _component_mass_value(
    component: Any,
) -> tuple[str, float] | None:
    if component.amount is None:
        return None
    value = float(component.amount)
    unit = _canonical_unit(component.unit)
    if unit in {"kg/m3", "kgm-3", "kgm3"}:
        return "kg_m3", value
    if component.role == "water" and unit in {
        "l/m3",
        "lm-3",
        "lm3",
        "liter/m3",
        "litre/m3",
    }:
        return "kg_m3", value
    if unit in {"g", "gram", "grams"}:
        return "batch_mass", value
    if unit in {"kg", "kilogram", "kilograms"}:
        return "batch_mass", value * 1000.0
    if unit in {"mg", "milligram", "milligrams"}:
        return "batch_mass", value / 1000.0
    if unit in {
        "%",
        "pct",
        "percent",
        "mass%",
        "mass/%",
        "wt%",
        "wt/%",
        "w%",
        "w/%",
        "weight%",
        "weightpercent",
    }:
        return "reported_mass_percent", value
    return None


def _select_component_representation(
    groups: dict[str, dict[str, float]],
    roles_by_group: dict[str, dict[str, str]],
) -> tuple[str | None, dict[str, float], dict[str, str]]:
    for basis in ("kg_m3", "reported_mass_percent", "batch_mass"):
        values = groups.get(basis, {})
        roles = roles_by_group.get(basis, {})
        if len(values) < 2:
            continue
        total = sum(value for value in values.values() if value >= 0)
        if total <= 0:
            continue
        if basis == "reported_mass_percent" and not 95 <= total <= 105:
            continue
        fractions = {
            key: value / total for key, value in values.items()
        }
        return basis, fractions, roles
    return None, {}, {}


def compile_cementitious_rows(
    extraction: CementitiousPaperExtraction,
    *,
    require_verified: bool,
) -> tuple[list[CementitiousDatasetRow], list[str]]:
    rows: list[CementitiousDatasetRow] = []
    global_issues: list[str] = []
    if extraction.conflicts:
        global_issues.extend(
            f"unresolved conflict: {item.field_name}"
            for item in extraction.conflicts
            if item.resolution == "unresolved"
        )
    for record in extraction.records:
        field_map = record.field_map()
        duplicates = [
            name
            for name in MIXTURE_FIELD_DESCRIPTIONS
            if sum(field.name == name for field in record.fields) > 1
        ]
        review = [f"duplicate field: {name}" for name in duplicates]
        observations = []
        for observation in record.strength_observations:
            if not _reported_strength_is_experimental(observation):
                review.append(
                    "strength evidence describes a target, grade or relative "
                    "change rather than a measured experimental value"
                )
                continue
            age = _reported_numeric(
                observation.age_days,
                require_verified=require_verified,
            )
            strength = _reported_numeric(
                observation.compressive_strength_mpa,
                require_verified=require_verified,
            )
            if age is not None and strength is not None:
                observations.append((age, strength, observation))
        exact_28 = [
            item for item in observations if abs(item[0] - 28.0) < 1e-9
        ]
        if not exact_28:
            global_issues.append(f"{record.record_id}: no verified 28 d value")
            global_issues.extend(
                f"{record.record_id}: {item}" for item in review
            )
            continue
        if len(exact_28) > 1:
            review.append("multiple 28 d strength observations")
        age, strength, observation = exact_28[0]
        components: dict[str, float] = {}
        roles: dict[str, str] = {}
        component_groups: dict[str, dict[str, float]] = {}
        role_groups: dict[str, dict[str, str]] = {}
        dosage_candidates: dict[str, float] = {}
        dosage_bases: dict[str, str] = {}
        dosage_roles: dict[str, str] = {}
        evidence: dict[str, EvidenceSpan] = {
            "target_age_days": observation.age_days.evidence,
            "compressive_strength_28d_mpa": (
                observation.compressive_strength_mpa.evidence
            ),
        }
        for component in record.components:
            if component.status != "reported":
                continue
            if require_verified and not component.evidence.verified:
                review.append(
                    f"unverified component: {component.raw_name}"
                )
                continue
            if component.amount is None:
                continue
            normalized = _component_mass_value(component)
            if normalized is None:
                review.append(
                    f"component has no compatible mass basis: "
                    f"{component.raw_name} ({component.unit}, "
                    f"basis={component.basis})"
                )
                continue
            key = _component_feature_key(component)
            basis, amount = normalized
            group = component_groups.setdefault(basis, {})
            group_roles = role_groups.setdefault(basis, {})
            if key in group:
                disambiguated = (
                    f"{key}__{_feature_token(str(component.raw_name))}"
                )
                if disambiguated in group:
                    review.append(
                        f"duplicate component on {basis}: {key}"
                    )
                    continue
                key = disambiguated
                review.append(
                    f"canonical collision disambiguated on {basis}: {key}"
                )
            group[key] = amount
            group_roles[key] = component.role
            if basis == "kg_m3":
                components[key] = amount
            if basis == "reported_mass_percent":
                dosage_candidates[key] = amount / 100.0
                dosage_bases[key] = (
                    component.basis or "reported percentage"
                )
                dosage_roles[key] = component.role
            evidence[f"component.{key}"] = component.evidence

        def numeric_field(name: str, allowed_units: set[str]) -> float | None:
            datum = field_map.get(name)
            if datum is None:
                return None
            value = _reported_numeric(
                datum,
                require_verified=require_verified,
            )
            if value is None:
                return None
            if allowed_units and _canonical_unit(datum.unit) not in allowed_units:
                review.append(f"unsupported unit: {name}={datum.unit}")
                return None
            evidence[name] = datum.evidence
            return value

        def text_field(name: str) -> str | None:
            datum = field_map.get(name)
            if datum is None or datum.status != "reported":
                return None
            if require_verified and not datum.evidence.verified:
                return None
            if not isinstance(datum.value, str):
                return None
            evidence[name] = datum.evidence
            return datum.value

        water_binder = numeric_field(
            "water_binder_ratio",
            {"", "ratio", "-", "dimensionless", "massratio"},
        )
        liquid_binder = numeric_field(
            "liquid_binder_ratio",
            {"", "ratio", "-", "dimensionless", "massratio"},
        )
        activator_modulus = numeric_field(
            "activator_modulus",
            {"", "ratio", "-", "dimensionless", "massratio"},
        )
        activator_concentration = numeric_field(
            "activator_concentration_mol_l",
            {"mol/l", "moll-1", "m", "moldm-3", "moldm3"},
        )
        curing_temperature = numeric_field(
            "curing_temperature_c",
            {"c", "°c", "degc"},
        )
        relative_humidity = numeric_field(
            "relative_humidity_pct",
            {"%", "pct", "percent"},
        )
        component_basis, mass_fractions, selected_roles = (
            _select_component_representation(
                component_groups,
                role_groups,
            )
        )
        if component_basis != "kg_m3":
            components = {}
        reported_dosages = {}
        reported_dosage_bases = {}
        if component_basis != "reported_mass_percent":
            reported_dosages = dosage_candidates
            reported_dosage_bases = dosage_bases
        roles = {**selected_roles, **dosage_roles}
        if component_basis is None:
            review.append("no internally consistent mixture mass basis")
        has_binder = any(
            role in {
                "cement",
                "supplementary_cementitious_material",
                "waste_binder",
            }
            for role in roles.values()
        )
        has_liquid_definition = (
            any(role == "water" for role in roles.values())
            or water_binder is not None
            or liquid_binder is not None
        )
        model_ready = bool(
            component_basis is not None
            and has_binder
            and has_liquid_definition
            and not any(
                item.startswith("duplicate") for item in review
            )
        )
        rows.append(
            CementitiousDatasetRow(
                paper_id=extraction.source_id,
                record_id=record.record_id,
                target_age_days=age,
                compressive_strength_28d_mpa=strength,
                component_amounts_kg_m3=components,
                component_mass_fractions=mass_fractions,
                component_reported_dosages=reported_dosages,
                component_dosage_bases=reported_dosage_bases,
                component_basis=component_basis,
                component_roles=roles,
                water_binder_ratio=water_binder,
                liquid_binder_ratio=liquid_binder,
                activator_modulus=activator_modulus,
                activator_concentration_mol_l=activator_concentration,
                curing_temperature_c=curing_temperature,
                curing_regime=text_field("curing_regime"),
                relative_humidity_pct=relative_humidity,
                specimen_geometry=text_field("specimen_geometry"),
                test_standard=text_field("test_standard"),
                source_evidence=evidence,
                model_ready=model_ready,
                review_items=review,
            )
        )
    rows, collision_issues = _reject_conflicting_feature_collisions(rows)
    return rows, global_issues + collision_issues


def _prediction_signature(row: CementitiousDatasetRow) -> str:
    payload = {
        "component_amounts_kg_m3": row.component_amounts_kg_m3,
        "component_mass_fractions": row.component_mass_fractions,
        "component_reported_dosages": row.component_reported_dosages,
        "component_dosage_bases": row.component_dosage_bases,
        "component_basis": row.component_basis,
        "water_binder_ratio": row.water_binder_ratio,
        "liquid_binder_ratio": row.liquid_binder_ratio,
        "activator_modulus": row.activator_modulus,
        "activator_concentration_mol_l": (
            row.activator_concentration_mol_l
        ),
        "curing_temperature_c": row.curing_temperature_c,
        "curing_regime": row.curing_regime,
        "relative_humidity_pct": row.relative_humidity_pct,
        "specimen_geometry": row.specimen_geometry,
        "test_standard": row.test_standard,
    }
    return json.dumps(payload, sort_keys=True, ensure_ascii=True)


def _reject_conflicting_feature_collisions(
    rows: list[CementitiousDatasetRow],
) -> tuple[list[CementitiousDatasetRow], list[str]]:
    by_signature: dict[str, list[int]] = {}
    for index, row in enumerate(rows):
        by_signature.setdefault(_prediction_signature(row), []).append(index)
    collisions: set[int] = set()
    issues = []
    for indices in by_signature.values():
        strengths = {
            round(rows[index].compressive_strength_28d_mpa, 8)
            for index in indices
        }
        if len(indices) < 2 or len(strengths) < 2:
            continue
        record_ids = [rows[index].record_id for index in indices]
        issues.append(
            "conflicting targets for identical engineering features: "
            + ", ".join(record_ids)
        )
        collisions.update(indices)
    if not collisions:
        return rows, issues
    updated = []
    for index, row in enumerate(rows):
        if index not in collisions:
            updated.append(row)
            continue
        updated.append(
            row.model_copy(
                update={
                    "model_ready": False,
                    "review_items": [
                        *row.review_items,
                        (
                            "identical engineering features have conflicting "
                            "28 d strengths; a treatment or composition "
                            "variable is missing"
                        ),
                    ],
                }
            )
        )
    return updated, issues


def _flatten_rows(rows: list[CementitiousDatasetRow]) -> list[dict[str, Any]]:
    component_names = sorted(
        {
            name
            for row in rows
            for name in (
                set(row.component_amounts_kg_m3)
                | set(row.component_mass_fractions)
                | set(row.component_reported_dosages)
            )
        }
    )
    flattened = []
    for row in rows:
        item = {
            "paper_id": row.paper_id,
            "record_id": row.record_id,
            "target_age_days": row.target_age_days,
            "compressive_strength_28d_mpa": (
                row.compressive_strength_28d_mpa
            ),
            "water_binder_ratio": row.water_binder_ratio,
            "liquid_binder_ratio": row.liquid_binder_ratio,
            "activator_modulus": row.activator_modulus,
            "activator_concentration_mol_l": (
                row.activator_concentration_mol_l
            ),
            "curing_temperature_c": row.curing_temperature_c,
            "curing_regime": row.curing_regime,
            "relative_humidity_pct": row.relative_humidity_pct,
            "specimen_geometry": row.specimen_geometry,
            "test_standard": row.test_standard,
            "component_basis": row.component_basis,
            "component_reported_dosages": (
                row.component_reported_dosages
            ),
            "component_dosage_bases": row.component_dosage_bases,
            "model_ready": row.model_ready,
            "review_items": " | ".join(row.review_items),
        }
        item.update(
            {
                f"component_{name}_kg_m3": (
                    row.component_amounts_kg_m3.get(name)
                )
                for name in component_names
            }
        )
        item.update(
            {
                f"component_{name}_mass_fraction": (
                    row.component_mass_fractions.get(name)
                )
                for name in component_names
            }
        )
        item.update(
            {
                f"component_{name}_reported_dosage": (
                    row.component_reported_dosages.get(name)
                )
                for name in component_names
            }
        )
        flattened.append(item)
    return flattened


def _compile_dataset_outputs(
    extraction: CementitiousPaperExtraction,
    output: Path,
    *,
    method: str,
    evidence_issues: list[str] | None = None,
) -> tuple[
    list[CementitiousDatasetRow],
    list[str],
    str,
    str | None,
]:
    rows, compile_issues = compile_cementitious_rows(
        extraction,
        require_verified=method == "full_agent",
    )
    _write_json(output / "dataset_rows.json", rows)
    flat_rows = _flatten_rows(rows)
    csv_path = output / "dataset_rows.csv"
    if flat_rows:
        with csv_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(
                stream,
                fieldnames=list(flat_rows[0]),
                lineterminator="\n",
            )
            writer.writeheader()
            writer.writerows(flat_rows)
    else:
        csv_path.write_text("", encoding="utf-8")
    review_items = sorted(
        set(
            (evidence_issues or [])
            + compile_issues
            + [
                f"{row.record_id}: {item}"
                for row in rows
                for item in row.review_items
            ]
        )
    )
    model_ready = sum(row.model_ready for row in rows)
    if not rows:
        status = "abstained"
        reason = "no_28d_strength_records_compiled"
    elif method == "full_agent" and (review_items or model_ready < len(rows)):
        status = "needs_review"
        reason = None
    else:
        status = "completed"
        reason = None
    return rows, review_items, status, reason


def recompile_cementitious_output(
    output_dir: str | Path,
    *,
    paper_id: str,
) -> CementitiousRunResult:
    output = Path(output_dir)
    result_path = output / "run_result.json"
    result = CementitiousRunResult.model_validate_json(
        result_path.read_text(encoding="utf-8")
    )
    extraction_path = output / "extraction.json"
    if not extraction_path.exists():
        return result
    extraction = CementitiousPaperExtraction.model_validate_json(
        extraction_path.read_text(encoding="utf-8")
    ).model_copy(update={"source_id": paper_id}, deep=True)
    evidence_issues = []
    if result.method == "full_agent":
        evidence_issues = [
            f"unverified evidence: {label}"
            for evidence, label in _iter_evidence(extraction)
            if not evidence.verified
        ]
    rows, review_items, status, reason = _compile_dataset_outputs(
        extraction,
        output,
        method=result.method,
        evidence_issues=evidence_issues,
    )
    audit_log = [
        *result.audit_log,
        {
            "event": "deterministic_recompile",
            "representation": (
                "kg_m3_batch_mass_or_complete_mass_percent_v2"
            ),
            "paper_id": paper_id,
            "compiled_rows": len(rows),
            "model_ready_row_count": sum(row.model_ready for row in rows),
        },
    ]
    updated = result.model_copy(
        update={
            "status": status,
            "dataset_rows_path": str(output / "dataset_rows.csv"),
            "compiled_row_count": len(rows),
            "model_ready_row_count": sum(row.model_ready for row in rows),
            "review_items": review_items,
            "abstention_reason": reason,
            "audit_log": audit_log,
        }
    )
    _write_json(result_path, updated)
    return updated


def _select_cementitious_source_text(
    document: DocumentArtifact,
    *,
    max_chars: int,
) -> tuple[str, list[int]]:
    if document.char_count <= max_chars:
        return document.source_text, [
            page.page_number for page in document.pages
        ]
    keywords = {
        "mix proportion": 6,
        "mixture proportion": 6,
        "mix design": 6,
        "compressive strength": 6,
        "28 day": 5,
        "28-day": 5,
        "curing": 4,
        "kg/m3": 5,
        "kg m−3": 5,
        "water/binder": 4,
        "water-to-binder": 4,
        "activator": 3,
        "table": 2,
        "supplementary": 1,
    }
    scored: list[tuple[int, int, str]] = []
    for page in document.pages:
        normalized = page.text.casefold()
        score = sum(
            weight * normalized.count(keyword)
            for keyword, weight in keywords.items()
        )
        if page.page_number <= 2:
            score += 4
        scored.append((score, page.page_number, page.text))
    page_text = {
        page.page_number: page.text for page in document.pages
    }
    ordered_pages = []
    seen_pages = set()
    for _, page_number, _ in sorted(
        scored,
        key=lambda item: (-item[0], item[1]),
    ):
        for candidate in (page_number, page_number - 1, page_number + 1):
            if candidate not in page_text or candidate in seen_pages:
                continue
            seen_pages.add(candidate)
            ordered_pages.append(candidate)
    selected: list[tuple[int, str]] = []
    used = 0
    for page_number in ordered_pages:
        text = page_text[page_number]
        block = f"[PAGE {page_number}]\n{text}\n\n"
        if used + len(block) > max_chars and selected:
            continue
        selected.append((page_number, text))
        used += len(block)
        if used >= max_chars:
            break
    selected.sort()
    return (
        "\n\n".join(
            f"[PAGE {page_number}]\n{text}"
            for page_number, text in selected
        ),
        [page_number for page_number, _ in selected],
    )


def run_cementitious_extraction(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    method: str,
    client: LLMClient | Any | None = None,
    max_retries: int = 2,
    max_source_chars: int = 160_000,
    paper_id: str | None = None,
) -> CementitiousRunResult:
    if method not in METHODS:
        raise ValueError(f"unsupported extraction method: {method}")
    source = Path(input_path)
    assert_runtime_source_is_not_gold(source)
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    document = ingest_document(source)
    _write_json(output / "document.json", document)
    model_client = client or LLMClient()
    audit = [
        {
            "event": "ingest",
            "document_id": document.document_id,
            "pages": len(document.pages),
            "char_count": document.char_count,
        }
    ]
    run_id = f"cement_{uuid.uuid4().hex[:16]}"
    if document.scanned_pdf_suspected:
        result = CementitiousRunResult(
            run_id=run_id,
            method=method,
            status="abstained",
            document_id=document.document_id,
            model_mode=_model_attr(model_client, "mode", "custom_client"),
            model_id=_model_attr(model_client, "model", "custom_model"),
            extraction_path=None,
            dataset_rows_path=None,
            extracted_record_count=0,
            compiled_row_count=0,
            model_ready_row_count=0,
            review_items=["OCR required"],
            abstention_reason="scanned_pdf_without_ocr",
            audit_log=audit,
        )
        _write_json(output / "run_result.json", result)
        return result
    source_text, selected_pages = _select_cementitious_source_text(
        document,
        max_chars=max_source_chars,
    )
    source_text, nul_count = sanitize_model_source_text(source_text)
    audit.append(
        {
            "event": "select_source_pages",
            "selected_pages": selected_pages,
            "selected_chars": len(source_text),
            "removed_nul_characters": nul_count,
        }
    )
    system, user = _prompt(
        method=method,
        document_id=document.document_id,
        source_text=source_text,
    )
    extraction = None
    errors = []
    for attempt in range(1, max_retries + 2):
        try:
            raw = model_client.chat_json_schema(
                system,
                user,
                cementitious_extraction_schema(),
                schema_name=f"{ADAPTER}_{method}",
            )
            normalized_raw, normalization_notes = (
                normalize_cementitious_payload(raw)
            )
            candidate = CementitiousPaperExtraction.model_validate(
                normalized_raw
            )
            if candidate.document_id != document.document_id:
                raise ValueError("document_id differs from input")
            extraction = candidate.model_copy(
                update={
                    "source_id": paper_id or document.document_id
                },
                deep=True,
            )
            audit.append(
                {
                    "event": "extract",
                    "attempt": attempt,
                    "records": len(candidate.records),
                    "payload_normalizations": len(
                        normalization_notes
                    ),
                }
            )
            break
        except (ValidationError, ValueError, RuntimeError) as exc:
            errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
            user += (
                "\n\nRETRY: Return the exact requested schema. Keep "
                f"DOCUMENT_ID={document.document_id}. Use null and "
                "not_reported rather than inventing values."
            )
    if extraction is None:
        result = CementitiousRunResult(
            run_id=run_id,
            method=method,
            status="failed",
            document_id=document.document_id,
            model_mode=_model_attr(model_client, "mode", "custom_client"),
            model_id=_model_attr(model_client, "model", "custom_model"),
            extraction_path=None,
            dataset_rows_path=None,
            extracted_record_count=0,
            compiled_row_count=0,
            model_ready_row_count=0,
            review_items=errors,
            abstention_reason="structured_extraction_failed",
            audit_log=audit,
        )
        _write_json(output / "run_result.json", result)
        return result
    evidence_issues = []
    if method == "full_agent":
        evidence_issues = verify_extraction_evidence(extraction, document)
    _write_json(output / "extraction.json", extraction)
    rows, review_items, status, reason = _compile_dataset_outputs(
        extraction,
        output,
        method=method,
        evidence_issues=evidence_issues,
    )
    model_ready = sum(row.model_ready for row in rows)
    audit.extend(
        [
            {
                "event": "verify_evidence",
                "enabled": method == "full_agent",
                "issues": len(evidence_issues),
            },
            {
                "event": "compile_dataset",
                "compiled_rows": len(rows),
                "model_ready_row_count": model_ready,
            },
        ]
    )
    result = CementitiousRunResult(
        run_id=run_id,
        method=method,
        status=status,
        document_id=document.document_id,
        model_mode=_model_attr(model_client, "mode", "custom_client"),
        model_id=_model_attr(model_client, "model", "custom_model"),
        extraction_path=str(output / "extraction.json"),
        dataset_rows_path=str(output / "dataset_rows.csv"),
        extracted_record_count=len(extraction.records),
        compiled_row_count=len(rows),
        model_ready_row_count=model_ready,
        review_items=review_items,
        abstention_reason=reason,
        audit_log=audit,
    )
    _write_json(output / "run_result.json", result)
    return result
