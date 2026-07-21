from __future__ import annotations

import re
from typing import Any

from solid_waste_lci_agent.alkali_activated_binder_lca import (
    IMPACT_KEYS,
    compute_impacts,
    normalized_flows,
    processing_energy_crossover,
    strength_normalized_impact,
)
from solid_waste_lci_agent.background_profiles import (
    BackgroundFactorService,
    compact_background_audit,
)
from solid_waste_lci_agent.generic_schema import (
    Abstention,
    CompiledPassport,
    GenericPaperExtraction,
    PluginResult,
)

from .base import ProcessPlugin, canonical_unit, is_reported_numeric


def _safe_identifier(value: str) -> str:
    return (
        re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_")
        or "SOURCE"
    )[:48].upper()


def _kg(value: float, unit: str | None) -> float:
    canonical = canonical_unit(unit)
    if canonical in {"kg", "kilogram", "kilograms"}:
        return float(value)
    if canonical in {"g", "gram", "grams"}:
        return float(value) / 1000
    raise ValueError(f"Unsupported mass unit: {unit!r}")


class AlkaliActivatedBinderPlugin(ProcessPlugin):
    archetype = "alkali_activated_binder"
    record_fields = {
        "primary_waste_precursor_mass": (
            "mass of the primary solid-waste precursor"
        ),
        "secondary_precursor_mass": (
            "mass of the second precursor such as fly ash"
        ),
        "other_precursor_mass": "mass of any remaining solid precursor",
        "sodium_silicate_mass": "sodium silicate mass in the activator",
        "sodium_hydroxide_mass": "sodium hydroxide mass in the activator",
        "water_mass": "water or alkaline-wastewater mass",
        "compressive_strength_28d_mpa": (
            "28-day compressive strength"
        ),
        "curing_temperature_c": "curing temperature",
        "curing_duration_h": "active curing duration",
        "curing_electricity_kwh_per_kg_product": (
            "measured curing electricity per kg product"
        ),
    }
    global_fields = {
        "prehydration_reported": (
            "whether precursor pre-hydration is reported"
        ),
        "drying_temperature_c": "precursor drying temperature",
        "drying_duration_h": "precursor drying duration",
        "grinding_size_um": "reported upper particle size after grinding",
        "processing_electricity_kwh_per_kg_waste": (
            "measured drying and grinding electricity per kg waste"
        ),
        "transport_distance_km": "reported transport distance",
        "activator_modulus": "SiO2/Na2O molar ratio",
        "liquid_to_solid_ratio": "reported liquid-to-solid mass ratio",
    }

    def build_prompt(
        self,
        *,
        document_id: str,
        source_text: str,
    ) -> tuple[str, str]:
        system = (
            "Extract only source-reported alkali-activated binder batch "
            "inventories and performance. Do not convert batch masses, "
            "estimate energy, digitize a graph, or infer missing values. "
            "Every reported value requires an exact quote, page, and "
            "table/figure or section locator. Keep SS and pre-treated WSS "
            "and distinct curing routes as separate records. If the same "
            "batch recipe explicitly permits either water or wastewater but "
            "the reported strength is only assigned to the shared precursor "
            "and curing route, retain one shared record, use the reported "
            "liquid mass as water_mass, and mark liquid identity unresolved "
            "in notes rather than discarding the complete mass inventory."
        )
        record_fields = "\n".join(
            f"- {key}: {value}"
            for key, value in self.record_fields.items()
        )
        global_fields = "\n".join(
            f"- {key}: {value}"
            for key, value in self.global_fields.items()
        )
        user = f"""
DOCUMENT_ID: {document_id}
ARCHETYPE: alkali_activated_binder

Create one record for each formulation and curing combination for which a
complete batch inventory and 28-day strength are explicitly reported. Use
the following record fields exactly:
{record_fields}

Use the following global fields exactly:
{global_fields}

Mass may be reported in g or kg. Use status not_reported and null rather than
guessing. Do not use external sources, prior results, or a gold file.

SOURCE:
{source_text}
""".strip()
        return system, user

    def _issues(
        self,
        extraction: GenericPaperExtraction,
    ) -> tuple[list[str], list[str]]:
        missing: list[str] = []
        unit_issues: list[str] = []
        required = {
            "primary_waste_precursor_mass",
            "secondary_precursor_mass",
            "sodium_silicate_mass",
            "sodium_hydroxide_mass",
            "water_mass",
            "compressive_strength_28d_mpa",
        }
        if not extraction.records:
            missing.append("at least one complete binder record")
        for record in extraction.records:
            fields = record.field_map()
            for name in required:
                datum = fields.get(name)
                if datum is None or not is_reported_numeric(datum):
                    missing.append(f"{record.record_id}.{name}")
            for name in required - {"compressive_strength_28d_mpa"}:
                datum = fields.get(name)
                if (
                    datum
                    and datum.status == "reported"
                    and canonical_unit(datum.unit)
                    not in {"g", "gram", "grams", "kg", "kilogram", "kilograms"}
                ):
                    unit_issues.append(
                        f"{record.record_id}.{name}: {datum.unit!r}"
                    )
        return sorted(set(missing)), sorted(set(unit_issues))

    def _compile_cases(
        self,
        extraction: GenericPaperExtraction,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        cases: list[dict[str, Any]] = []
        evidence: dict[str, Any] = {}
        for record in extraction.records:
            fields = record.field_map()

            def mass(name: str, *, optional: bool = False) -> float:
                datum = fields.get(name)
                if datum is None or not is_reported_numeric(datum):
                    return 0.0 if optional else float("nan")
                return _kg(float(datum.value), datum.unit)

            def optional_number(name: str) -> float | None:
                datum = fields.get(name)
                if datum is None or not is_reported_numeric(datum):
                    return None
                return float(datum.value)

            case = {
                "mix_id": record.record_id,
                "primary_waste_precursor_kg": mass(
                    "primary_waste_precursor_mass"
                ),
                "secondary_precursor_kg": mass(
                    "secondary_precursor_mass"
                ),
                "other_precursor_kg": mass(
                    "other_precursor_mass", optional=True
                ),
                "sodium_silicate_kg": mass("sodium_silicate_mass"),
                "sodium_hydroxide_kg": mass(
                    "sodium_hydroxide_mass"
                ),
                "water_kg": mass("water_mass"),
                "compressive_strength_28d_mpa": float(
                    fields["compressive_strength_28d_mpa"].value
                ),
                "curing_temperature_c": optional_number(
                    "curing_temperature_c"
                ),
                "curing_duration_h": optional_number(
                    "curing_duration_h"
                ),
                "curing_electricity_kwh_per_kg_product": (
                    optional_number(
                        "curing_electricity_kwh_per_kg_product"
                    )
                ),
            }
            case["normalized_mass_fractions"] = normalized_flows(case)
            case["input_mass_closure"] = sum(
                case["normalized_mass_fractions"].values()
            )
            cases.append(case)
            for name, datum in fields.items():
                evidence[
                    f"records.{record.record_id}.{name}"
                ] = datum.evidence
        return cases, evidence

    def _downstream(
        self,
        cases: list[dict[str, Any]],
    ) -> dict[str, Any]:
        bundle = BackgroundFactorService(
            self.project_root
            / "data/background_databases/derived"
            / "ecoinvent_3_10_cumulative_lcia_index.sqlite"
        ).resolve_profile(self.archetype)
        if bundle.status != "resolved":
            raise RuntimeError(
                "Background factors require review: "
                + ", ".join(bundle.unresolved_factor_keys)
            )
        factors = bundle.factors_by_impact
        rows = []
        for case in cases:
            processing = 0.0
            curing = (
                case["curing_electricity_kwh_per_kg_product"]
                or 0.0
            )
            totals, contributions = compute_impacts(
                case,
                factors,
                processing_kwh_per_kg_primary_waste=processing,
                curing_kwh_per_kg_product=curing,
            )
            strength = case["compressive_strength_28d_mpa"]
            rows.append(
                {
                    "mix_id": case["mix_id"],
                    "compressive_strength_28d_mpa": strength,
                    "impacts_per_kg_fresh_mix": totals,
                    "impacts_per_kg_mix_per_mpa": {
                        impact: strength_normalized_impact(
                            value, strength
                        )
                        for impact, value in totals.items()
                    },
                    "hotspots": {
                        impact: max(row, key=row.get)
                        for impact, row in contributions.items()
                    },
                }
            )
        reference = cases[0]
        crossovers = {
            case["mix_id"]: {
                impact: processing_energy_crossover(
                    case,
                    reference,
                    factors,
                    impact_key=impact,
                )
                for impact in IMPACT_KEYS
            }
            for case in cases[1:]
        }
        return {
            "engine": "deterministic_alkali_activated_binder_v0.1",
            "background_factors": (
                "ecoinvent 3.10 cumulative LCIA resolver"
            ),
            "background_factor_audit": compact_background_audit(bundle),
            "functional_units": [
                "1 kg fresh alkali-activated mixture",
                "1 kg fresh mixture per MPa of 28-day strength",
            ],
            "scenario_assumptions": [
                "solid-waste precursor upstream burdens are cut off",
                "unreported precursor processing and curing energy are zero "
                "only in the named baseline and remain review items",
                "input masses are normalized without assuming cured-product "
                "mass after moisture loss",
                "no avoided cement credit is assigned",
            ],
            "case_results": rows,
            "decision": {
                "lowest_gwp_per_kg_fresh_mix": min(
                    rows,
                    key=lambda row: row[
                        "impacts_per_kg_fresh_mix"
                    ]["gwp100"],
                )["mix_id"],
                "lowest_gwp_strength_normalized": min(
                    rows,
                    key=lambda row: row[
                        "impacts_per_kg_mix_per_mpa"
                    ]["gwp100"],
                )["mix_id"],
            },
            "processing_energy_crossover_kwh_per_kg_primary_waste": (
                crossovers
            ),
        }

    def compile_and_run(
        self,
        extraction: GenericPaperExtraction,
    ) -> PluginResult:
        missing, unit_issues = self._issues(extraction)
        if missing or unit_issues:
            return PluginResult(
                status="abstained",
                passport=None,
                downstream=None,
                abstention=Abstention(
                    stage="compile_passport",
                    reason_code="missing_or_incompatible_binder_inventory",
                    message=(
                        "A source-grounded alkali-activated binder batch "
                        "inventory and 28-day strength are required."
                    ),
                    missing_fields=missing,
                    review_items=unit_issues,
                ),
                review_items=unit_issues,
            )
        cases, evidence = self._compile_cases(extraction)
        globals_ = extraction.global_field_map()
        requirements = {}
        unresolved = []
        for name, datum in globals_.items():
            evidence[f"global.{name}"] = datum.evidence
            if datum.status == "reported" and datum.evidence.verified:
                requirements[name] = datum.value
            else:
                requirements[name] = None
                unresolved.append(name)
        for case in cases:
            if case["curing_electricity_kwh_per_kg_product"] is None:
                unresolved.append(
                    f"{case['mix_id']}.curing_electricity"
                )
        passport = CompiledPassport(
            passport_id=f"WVP_{_safe_identifier(extraction.source_id)}",
            document_id=extraction.document_id,
            source_id=extraction.source_id,
            archetype=self.archetype,
            waste_names=extraction.waste_names,
            valorization_route=(
                extraction.valorization_route
                or "alkali-activated binder production"
            ),
            target_product=(
                extraction.target_product
                or "alkali-activated binder"
            ),
            replaced_material=extraction.replaced_material,
            replacement_basis="mass",
            functional_unit=(
                extraction.functional_unit
                or "1 kg fresh mixture and strength-normalized screening"
            ),
            foreground_cases=cases,
            process_requirements=requirements,
            performance_observations=[
                {
                    "mix_id": case["mix_id"],
                    "compressive_strength_28d_mpa": case[
                        "compressive_strength_28d_mpa"
                    ],
                }
                for case in cases
            ],
            system_boundary={
                "included": [
                    "alkaline activator",
                    "water",
                    "reported processing and curing electricity",
                ],
                "excluded_when_unreported": [
                    "transport",
                    "precursor processing",
                    "curing energy",
                    "moisture loss",
                    "end of life",
                ],
            },
            allocation={
                "mode": "cut_off_screening_baseline",
                "authority": "deterministic scenario",
            },
            unresolved_fields=sorted(set(unresolved)),
            conflicts=extraction.conflicts,
            field_evidence=evidence,
            data_status="model_extracted_source_grounded",
        )
        return PluginResult(
            status="needs_review" if unresolved else "completed",
            passport=passport,
            downstream=self._downstream(cases),
            abstention=None,
            review_items=[
                f"unresolved source field: {item}"
                for item in sorted(set(unresolved))
            ],
        )
