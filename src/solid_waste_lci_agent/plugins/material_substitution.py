from __future__ import annotations

import re
from typing import Any

from solid_waste_lci_agent.background_profiles import (
    BackgroundFactorService,
    compact_background_audit,
)
from solid_waste_lci_agent.copper_slag_lca import (
    CopperSlagScenario,
    break_even_processing_kwh_per_kg,
    compute_multi_impact,
    impact_totals,
    qualifies,
)
from solid_waste_lci_agent.generic_schema import (
    Abstention,
    CompiledPassport,
    GenericPaperExtraction,
    PluginResult,
)

from .base import ProcessPlugin, canonical_unit, is_reported_numeric


def _safe_identifier(value: str, *, limit: int = 48) -> str:
    identifier = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_")
    return (identifier or "SOURCE")[:limit].upper()


class MaterialSubstitutionPlugin(ProcessPlugin):
    archetype = "material_substitution"
    record_fields = {
        "replacement_pct": "reported replacement percentage",
        "cement_kg_m3": "cement mass per cubic metre",
        "waste_kg_m3": "solid-waste mass per cubic metre",
        "water_kg_m3": "water mass per cubic metre",
        "fine_aggregate_kg_m3": "fine aggregate mass per cubic metre",
        "coarse_aggregate_kg_m3": "coarse aggregate mass per cubic metre",
        "superplasticizer_kg_m3": "superplasticizer mass per cubic metre",
        "compressive_strength_28d_mpa": "28-day compressive strength",
        "late_age_compressive_strength_mpa": (
            "reported late-age compressive strength"
        ),
        "late_age_days": (
            "curing age in days for late-age compressive strength"
        ),
        "water_absorption_28d_pct": "28-day water absorption",
        "apparent_density_28d_kg_m3": "28-day apparent density",
        "permeable_voids_28d_pct": "28-day permeable voids",
    }
    global_fields = {
        "crushing_reported": "whether crushing is explicitly reported",
        "milling_reported": "whether milling is explicitly reported",
        "processing_electricity_kwh_per_kg_waste": (
            "reported industrial waste-processing electricity"
        ),
        "transport_distance_km": "reported waste transport distance",
    }

    def build_prompt(
        self,
        *,
        document_id: str,
        source_text: str,
    ) -> tuple[str, str]:
        system = (
            "You extract source-reported foreground process and performance "
            "data. Never infer an unreported number. Every reported datum "
            "must include the page number, table/figure identifier when "
            "available, and an exact quote copied from the supplied source. "
            "Use status not_reported with null value when the source is "
            "silent. Preserve mass versus volume replacement basis. Do not "
            "calculate impacts, rankings, ratios, or missing process energy."
        )
        field_lines = "\n".join(
            f"- {name}: {description}"
            for name, description in self.record_fields.items()
        )
        global_lines = "\n".join(
            f"- {name}: {description}"
            for name, description in self.global_fields.items()
        )
        user = f"""
DOCUMENT_ID: {document_id}
ARCHETYPE: material_substitution

Create one record for every complete concrete mixture. Map a source column
named copper_slag_kg_m3 or another named solid-waste component to the generic
field waste_kg_m3. Use these record fields exactly, one occurrence of every
field per record:
{field_lines}

Use these global fields exactly, one occurrence of every field:
{global_lines}

Required units are %, kg/m3 and MPa. A row quote may support several fields,
but it must be copied exactly. For a text input without explicit page markers,
use page 1. Do not use any external file, gold-standard JSON, or prior result.

SOURCE:
{source_text}
""".strip()
        return system, user

    def _required_missing(
        self,
        extraction: GenericPaperExtraction,
    ) -> list[str]:
        missing: list[str] = []
        expected = set(self.record_fields)
        required = {
            "replacement_pct",
            "cement_kg_m3",
            "waste_kg_m3",
            "water_kg_m3",
            "fine_aggregate_kg_m3",
            "coarse_aggregate_kg_m3",
            "compressive_strength_28d_mpa",
        }
        if len(extraction.records) < 2:
            missing.append("at least two mixture records")
        for record in extraction.records:
            fields = record.field_map()
            for name in required:
                value = fields.get(name)
                if value is None or not is_reported_numeric(value):
                    missing.append(f"{record.record_id}.{name}")
            duplicates = [
                name
                for name in expected
                if sum(
                    datum.name == name
                    for datum in record.fields
                )
                > 1
            ]
            missing.extend(
                f"{record.record_id}.{name}:duplicate"
                for name in duplicates
            )
        return sorted(set(missing))

    @staticmethod
    def _unit_issues(
        extraction: GenericPaperExtraction,
    ) -> list[str]:
        percent_fields = {
            "replacement_pct",
            "water_absorption_28d_pct",
            "permeable_voids_28d_pct",
        }
        strength_fields = {
            "compressive_strength_28d_mpa",
            "late_age_compressive_strength_mpa",
        }
        density_fields = {
            "cement_kg_m3",
            "waste_kg_m3",
            "water_kg_m3",
            "fine_aggregate_kg_m3",
            "coarse_aggregate_kg_m3",
            "superplasticizer_kg_m3",
            "apparent_density_28d_kg_m3",
        }
        issues: list[str] = []
        for record in extraction.records:
            for datum in record.fields:
                unit = canonical_unit(datum.unit)
                allowed: set[str] | None = None
                if datum.name in percent_fields:
                    allowed = {"%", "pct", "percent"}
                elif datum.name in strength_fields:
                    allowed = {"mpa"}
                elif datum.name == "late_age_days":
                    allowed = {"day", "days", "d"}
                elif datum.name in density_fields:
                    allowed = {
                        "kg/m3",
                        "kgm-3",
                        "kgm3",
                    }
                if (
                    allowed is not None
                    and datum.status == "reported"
                    and unit not in allowed
                ):
                    issues.append(
                        f"{record.record_id}.{datum.name}: "
                        f"unsupported unit {datum.unit!r}"
                    )
        return issues

    def _compile_cases(
        self,
        extraction: GenericPaperExtraction,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        cases: list[dict[str, Any]] = []
        evidence: dict[str, Any] = {}
        source_slug = _safe_identifier(extraction.source_id)
        for record in extraction.records:
            fields = record.field_map()

            def optional_number(name: str) -> float | None:
                datum = fields.get(name)
                if datum is None or not is_reported_numeric(datum):
                    return None
                return float(datum.value)

            replacement = float(fields["replacement_pct"].value)
            mix_id = (
                f"{source_slug}_REF"
                if replacement == 0
                else f"{source_slug}_W{replacement:g}"
            )
            case = {
                "mix_id": mix_id,
                "source_record_id": record.record_id,
                "replacement_pct": replacement,
                "replacement_basis": extraction.replacement_basis,
                "cement_kg_m3": float(fields["cement_kg_m3"].value),
                "waste_kg_m3": float(fields["waste_kg_m3"].value),
                "copper_slag_kg_m3": float(
                    fields["waste_kg_m3"].value
                ),
                "water_kg_m3": float(fields["water_kg_m3"].value),
                "fine_aggregate_kg_m3": float(
                    fields["fine_aggregate_kg_m3"].value
                ),
                "coarse_aggregate_kg_m3": float(
                    fields["coarse_aggregate_kg_m3"].value
                ),
                "superplasticizer_kg_m3": optional_number(
                    "superplasticizer_kg_m3"
                ),
                "compressive_strength_28d_mpa": float(
                    fields["compressive_strength_28d_mpa"].value
                ),
                "late_age_compressive_strength_mpa": optional_number(
                    "late_age_compressive_strength_mpa"
                ),
                "late_age_days": optional_number(
                    "late_age_days"
                ),
                "water_absorption_28d_pct": optional_number(
                    "water_absorption_28d_pct"
                ),
                "apparent_density_28d_kg_m3": optional_number(
                    "apparent_density_28d_kg_m3"
                ),
                "permeable_voids_28d_pct": optional_number(
                    "permeable_voids_28d_pct"
                ),
            }
            cases.append(case)
            for name, datum in fields.items():
                evidence[f"records.{mix_id}.{name}"] = datum.evidence
        cases.sort(key=lambda item: item["replacement_pct"])
        return cases, evidence

    def _downstream(
        self,
        cases: list[dict[str, Any]],
    ) -> dict[str, Any]:
        bundle = BackgroundFactorService(
            self.project_root
            / "data/background_databases/derived"
            / "ecoinvent_3_10_cumulative_lcia_index.sqlite"
        ).resolve_profile("material_substitution")
        if bundle.status != "resolved":
            raise RuntimeError(
                "Background factors require review: "
                + ", ".join(bundle.unresolved_factor_keys)
            )
        factors = bundle.factors_by_impact
        scenario = CopperSlagScenario(
            name="explicit_cutoff_screen",
            cement_transport_km=0.0,
            slag_transport_km=0.0,
            aggregate_transport_km=0.0,
            slag_processing_kwh_per_kg=0.0,
            mixing_electricity_kwh_per_m3=0.0,
            copper_allocation_fraction=0.0,
            recycling_direct_gwp_kgco2e_per_kg_slag=0.0,
            treatment_service_sign=0,
        )
        rows: list[dict[str, Any]] = []
        for case in cases:
            contributions = compute_multi_impact(
                case, factors, scenario
            )
            totals = impact_totals(contributions)
            strength_qualified = qualifies(
                case,
                strength_age_days=28,
                minimum_strength_mpa=25,
            )
            durability_available = (
                case.get("water_absorption_28d_pct") is not None
                and case.get("permeable_voids_28d_pct") is not None
            )
            durability_qualified = (
                qualifies(
                    case,
                    strength_age_days=28,
                    minimum_strength_mpa=25,
                    maximum_water_absorption_pct=10,
                    maximum_permeable_voids_pct=20,
                )
                if durability_available
                else None
            )
            rows.append(
                {
                    "mix_id": case["mix_id"],
                    "replacement_pct": case["replacement_pct"],
                    "qualified_28d_strength_ge_25": strength_qualified,
                    "durability_metrics_available": (
                        durability_available
                    ),
                    "qualified_strength_and_durability": (
                        durability_qualified
                    ),
                    "qualified_for_available_performance_rules": (
                        durability_qualified
                        if durability_available
                        else strength_qualified
                    ),
                    "impacts": totals,
                    "hotspots": {
                        impact: max(
                            breakdown,
                            key=breakdown.get,
                        )
                        for impact, breakdown in contributions.items()
                    },
                }
            )
        feasible = [
            row
            for row in rows
            if row["qualified_for_available_performance_rules"]
        ]
        waste_feasible = [
            row for row in feasible if row["replacement_pct"] > 0
        ]
        reference = next(
            (
                case
                for case in cases
                if float(case["replacement_pct"]) == 0
            ),
            None,
        )
        crossovers: dict[str, float | None] = {}
        if reference is not None:
            for case in cases:
                if float(case["replacement_pct"]) <= 0:
                    continue
                crossovers[case["mix_id"]] = (
                    break_even_processing_kwh_per_kg(
                        case,
                        reference,
                        factors,
                        scenario,
                        impact_key="gwp100",
                    )
                )
        return {
            "engine": "deterministic_material_substitution_v0.2",
            "background_factors": (
                "ecoinvent 3.10 cumulative LCIA resolver"
            ),
            "background_factor_audit": compact_background_audit(bundle),
            "functional_unit": (
                "1 m3 concrete satisfying the stated performance rule"
            ),
            "scenario_assumptions": [
                "waste upstream burden is cut off",
                "unreported transport and processing energy are set to zero "
                "only for the named baseline screen",
                "no avoided-disposal credit or co-product allocation is used",
                "when durability metrics are absent, qualification uses the "
                "reported 28-day compressive-strength rule only",
            ],
            "case_results": rows,
            "decision": {
                "lowest_gwp_unconstrained": min(
                    rows,
                    key=lambda row: row["impacts"]["gwp100"],
                )["mix_id"],
                "lowest_gwp_performance_qualified": (
                    min(
                        feasible,
                        key=lambda row: row["impacts"]["gwp100"],
                    )["mix_id"]
                    if feasible
                    else None
                ),
                "lowest_gwp_waste_route_performance_qualified": (
                    min(
                        waste_feasible,
                        key=lambda row: row["impacts"]["gwp100"],
                    )["mix_id"]
                    if waste_feasible
                    else None
                ),
            },
            "processing_energy_crossover_kwh_per_kg_waste": crossovers,
        }

    def compile_and_run(
        self,
        extraction: GenericPaperExtraction,
    ) -> PluginResult:
        missing = self._required_missing(extraction)
        unit_issues = self._unit_issues(extraction)
        if extraction.replacement_basis not in {"mass", "volume"}:
            missing.append("replacement_basis")
        if missing or unit_issues:
            return PluginResult(
                status="abstained",
                passport=None,
                downstream=None,
                abstention=Abstention(
                    stage="compile_passport",
                    reason_code="missing_or_incompatible_inventory",
                    message=(
                        "The material-substitution inventory cannot be "
                        "compiled without complete source-grounded mixture "
                        "and performance fields."
                    ),
                    missing_fields=missing,
                    review_items=unit_issues,
                ),
                review_items=unit_issues,
            )
        cases, evidence = self._compile_cases(extraction)
        global_map = extraction.global_field_map()
        process_requirements = {
            name: (
                datum.value
                if datum.status == "reported"
                and datum.evidence.verified
                else None
            )
            for name, datum in global_map.items()
        }
        for name, datum in global_map.items():
            evidence[f"global.{name}"] = datum.evidence
        unresolved = [
            name
            for name, value in process_requirements.items()
            if value is None
        ]
        unresolved.extend(
            conflict.field_name
            for conflict in extraction.conflicts
            if conflict.resolution == "unresolved"
        )
        for case in cases:
            for field in [
                "superplasticizer_kg_m3",
                "late_age_compressive_strength_mpa",
                "late_age_days",
                "water_absorption_28d_pct",
                "apparent_density_28d_kg_m3",
                "permeable_voids_28d_pct",
            ]:
                if case.get(field) is None:
                    unresolved.append(f"{case['mix_id']}.{field}")
        passport = CompiledPassport(
            passport_id=(
                f"WVP_{_safe_identifier(extraction.source_id)}"
            ),
            document_id=extraction.document_id,
            source_id=extraction.source_id,
            archetype=self.archetype,
            waste_names=extraction.waste_names,
            valorization_route=(
                extraction.valorization_route
                or "solid-waste substitution in concrete"
            ),
            target_product=(
                extraction.target_product or "concrete"
            ),
            replaced_material=extraction.replaced_material,
            replacement_basis=extraction.replacement_basis,
            functional_unit=(
                extraction.functional_unit
                or "1 m3 concrete satisfying stated performance limits"
            ),
            foreground_cases=cases,
            process_requirements=process_requirements,
            performance_observations=[
                {
                    "mix_id": case["mix_id"],
                    "compressive_strength_28d_mpa": case[
                        "compressive_strength_28d_mpa"
                    ],
                    "late_age_compressive_strength_mpa": case[
                        "late_age_compressive_strength_mpa"
                    ],
                    "late_age_days": case["late_age_days"],
                    "water_absorption_28d_pct": case[
                        "water_absorption_28d_pct"
                    ],
                    "permeable_voids_28d_pct": case[
                        "permeable_voids_28d_pct"
                    ],
                }
                for case in cases
            ],
            system_boundary={
                "type": "foreground plus cumulative-factor screen",
                "transport": "excluded when unreported",
                "waste_processing": "zero-burden baseline plus crossover",
            },
            allocation={
                "mode": "cut_off_screening_baseline",
                "authority": "explicit deterministic scenario",
            },
            unresolved_fields=sorted(set(unresolved)),
            conflicts=extraction.conflicts,
            field_evidence=evidence,
            data_status="model_extracted_source_grounded",
        )
        downstream = self._downstream(cases)
        review_items = [
            f"unresolved source field: {item}"
            for item in passport.unresolved_fields
        ]
        return PluginResult(
            status="needs_review" if review_items else "completed",
            passport=passport,
            downstream=downstream,
            abstention=None,
            review_items=review_items,
        )
