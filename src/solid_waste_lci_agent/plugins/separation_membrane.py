from __future__ import annotations

import re
from typing import Any

from solid_waste_lci_agent.background_profiles import (
    BackgroundFactorService,
    compact_background_audit,
)
from solid_waste_lci_agent.generic_schema import (
    Abstention,
    CompiledPassport,
    GenericPaperExtraction,
    PluginResult,
    SourceConflict,
)
from solid_waste_lci_agent.graphite_membrane_lca import (
    IMPACT_KEYS,
    GraphiteMembraneScenario,
    impact_contributions_per_m2,
    impacts_per_m2,
    impacts_per_m3_treated,
    qualifies,
    required_lifetime_ratio_to_match,
)

from .base import ProcessPlugin, canonical_unit, is_reported_numeric


def _safe_identifier(value: str, *, limit: int = 48) -> str:
    identifier = re.sub(r"[^A-Za-z0-9]+", "_", value).strip("_")
    return (identifier or "SOURCE")[:limit].upper()


class SeparationMembranePlugin(ProcessPlugin):
    archetype = "separation_membrane"
    record_fields = {
        "al2o3_sio2_molar_ratio": "reported Al2O3/SiO2 molar ratio",
        "gt_wt_pct": "graphite-tailings mass percentage",
        "fa_wt_pct": "fly-ash mass percentage",
        "ba_wt_pct": "bauxite mass percentage",
        "starch_phr": "starch addition in phr",
        "initial_water_flux_l_m2_h": "initial pure-water flux J0",
        "steady_flux_l_m2_h": "steady oily-water flux Js",
        "physical_cleaned_flux_l_m2_h": "post-physical-cleaning flux Jp",
        "chemical_cleaned_flux_l_m2_h": "post-chemical-cleaning flux Jc",
        "oil_rejection_lower_bound_pct": (
            "reported exact rejection or conservative reported lower bound"
        ),
    }
    global_fields = {
        "sintering_temperature_c": "sintering temperature",
        "transmembrane_pressure_bar": "filtration pressure",
        "methods_feed_concentration_mg_l": (
            "feed concentration in methods or narrative"
        ),
        "table_feed_concentration_mg_l": (
            "feed concentration in the performance table"
        ),
        "table1_first_sample_code": "first formulation sample code",
        "table3_first_sample_code": "first performance-table sample code",
        "narrative_chemical_frr_lower_bound_pct": (
            "narrative lower bound for chemical flux recovery"
        ),
        "support_areal_mass_min_kg_m2": (
            "lower reported support areal mass"
        ),
        "support_areal_mass_max_kg_m2": (
            "upper reported support areal mass"
        ),
        "firing_energy_min_kwh_per_kg": (
            "lower reported firing energy"
        ),
        "firing_energy_max_kwh_per_kg": (
            "upper reported firing energy"
        ),
        "representative_firing_energy_kwh_per_kg": (
            "reported representative firing energy"
        ),
    }

    def build_prompt(
        self,
        *,
        document_id: str,
        source_text: str,
    ) -> tuple[str, str]:
        system = (
            "You extract source-reported membrane formulation, process, "
            "and performance data. Never invent missing values and never "
            "calculate FRR, impacts, lifetime, throughput, or rankings. "
            "Every reported datum must contain an exact source quote, page "
            "number, and table/figure or section locator. Keep contradictory "
            "claims separate and list them as unresolved conflicts."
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
ARCHETYPE: separation_membrane

Create one record per membrane formulation, joining formulation and
performance rows only when the source identifiers support the join. Use the
Table 1 formulation code as record_id while preserving a differently printed
Table 3 code in the global field table3_first_sample_code.

Use these record fields exactly, one occurrence of every field per record:
{field_lines}

Use these global fields exactly, one occurrence of every field:
{global_lines}

Units are molar ratio (unitless), wt%, phr, L/m2/h, %, degrees C, bar, mg/L,
kg/m2 and kWh/kg. For rejection, an explicit statement that all samples
exceed a threshold may be used as a conservative lower bound for each record.
For a text input without page markers, use page 1. Do not use any external
file, gold-standard JSON, or prior result.

SOURCE:
{source_text}
""".strip()
        return system, user

    def _required_missing(
        self,
        extraction: GenericPaperExtraction,
    ) -> list[str]:
        missing: list[str] = []
        if len(extraction.records) < 2:
            missing.append("at least two membrane records")
        for record in extraction.records:
            fields = record.field_map()
            for name in self.record_fields:
                datum = fields.get(name)
                if datum is None or not is_reported_numeric(datum):
                    missing.append(f"{record.record_id}.{name}")
        globals_ = extraction.global_field_map()
        required_globals = {
            "sintering_temperature_c",
            "transmembrane_pressure_bar",
            "support_areal_mass_min_kg_m2",
            "support_areal_mass_max_kg_m2",
            "representative_firing_energy_kwh_per_kg",
        }
        for name in required_globals:
            datum = globals_.get(name)
            if datum is None or not is_reported_numeric(datum):
                missing.append(f"global.{name}")
        return sorted(set(missing))

    @staticmethod
    def _mass_basis_supported_by_units(
        extraction: GenericPaperExtraction,
    ) -> bool:
        if not extraction.records:
            return False
        for record in extraction.records:
            fields = record.field_map()
            components = [
                fields.get("gt_wt_pct"),
                fields.get("fa_wt_pct"),
                fields.get("ba_wt_pct"),
            ]
            if any(
                item is None or not is_reported_numeric(item)
                for item in components
            ):
                return False
            units = {
                canonical_unit(item.unit)
                for item in components
                if item is not None
            }
            if not units.issubset(
                {"%", "wt%", "wt.%", "wtpercent"}
            ):
                return False
            total = sum(float(item.value) for item in components)
            if not 99.0 <= total <= 101.0:
                return False
        return True

    @staticmethod
    def _unit_issues(
        extraction: GenericPaperExtraction,
    ) -> list[str]:
        allowed = {
            "gt_wt_pct": {"%", "wt%", "wt.%", "wtpercent"},
            "fa_wt_pct": {"%", "wt%", "wt.%", "wtpercent"},
            "ba_wt_pct": {"%", "wt%", "wt.%", "wtpercent"},
            "starch_phr": {"phr"},
            "initial_water_flux_l_m2_h": {
                "l/m2/h",
                "lm-2h-1",
                "lm2h",
            },
            "steady_flux_l_m2_h": {
                "l/m2/h",
                "lm-2h-1",
                "lm2h",
            },
            "physical_cleaned_flux_l_m2_h": {
                "l/m2/h",
                "lm-2h-1",
                "lm2h",
            },
            "chemical_cleaned_flux_l_m2_h": {
                "l/m2/h",
                "lm-2h-1",
                "lm2h",
            },
            "oil_rejection_lower_bound_pct": {"%", "pct", "percent"},
        }
        issues: list[str] = []
        for record in extraction.records:
            for datum in record.fields:
                expected = allowed.get(datum.name)
                if (
                    expected is not None
                    and datum.status == "reported"
                    and canonical_unit(datum.unit) not in expected
                ):
                    issues.append(
                        f"{record.record_id}.{datum.name}: "
                        f"unsupported unit {datum.unit!r}"
                    )
        return issues

    def _derive_conflicts(
        self,
        extraction: GenericPaperExtraction,
        cases: list[dict[str, Any]],
    ) -> list[SourceConflict]:
        conflicts: list[SourceConflict] = []
        for conflict in extraction.conflicts:
            descriptor = (
                f"{conflict.conflict_type} {conflict.field_name}"
            ).casefold()
            if "feed" in descriptor and "concentration" in descriptor:
                canonical = "feed_concentration"
            elif (
                ("sample" in descriptor or "identifier" in descriptor)
                and ("code" in descriptor or "identifier" in descriptor)
            ):
                canonical = "sample_code"
            elif "frr" in descriptor or "flux recovery" in descriptor:
                canonical = "chemical_frr"
            else:
                canonical = conflict.conflict_type
            if canonical in {
                item.conflict_type for item in conflicts
            }:
                continue
            conflicts.append(
                conflict.model_copy(
                    update={"conflict_type": canonical}
                )
            )
        known = {item.conflict_type for item in conflicts}
        globals_ = extraction.global_field_map()
        methods = globals_.get("methods_feed_concentration_mg_l")
        table = globals_.get("table_feed_concentration_mg_l")
        if (
            "feed_concentration" not in known
            and methods
            and table
            and is_reported_numeric(methods)
            and is_reported_numeric(table)
            and float(methods.value) != float(table.value)
        ):
            conflicts.append(
                SourceConflict(
                    conflict_type="feed_concentration",
                    field_name="feed_concentration_mg_l",
                    values=[methods.value, table.value],
                    evidence=[methods.evidence, table.evidence],
                    resolution="unresolved",
                )
            )
        code1 = globals_.get("table1_first_sample_code")
        code3 = globals_.get("table3_first_sample_code")
        if (
            "sample_code" not in known
            and code1
            and code3
            and code1.status == "reported"
            and code3.status == "reported"
            and str(code1.value).replace("-1300C", "")
            != str(code3.value).replace("-1300C", "")
        ):
            conflicts.append(
                SourceConflict(
                    conflict_type="sample_code",
                    field_name="first_sample_code",
                    values=[code1.value, code3.value],
                    evidence=[code1.evidence, code3.evidence],
                    resolution="unresolved",
                )
            )
        narrative = globals_.get(
            "narrative_chemical_frr_lower_bound_pct"
        )
        if (
            "chemical_frr" not in known
            and narrative
            and is_reported_numeric(narrative)
        ):
            table_frr = [
                float(case["chemical_frr_pct"]) for case in cases
            ]
            if any(value < float(narrative.value) for value in table_frr):
                conflicts.append(
                    SourceConflict(
                        conflict_type="chemical_frr",
                        field_name="chemical_frr_pct",
                        values=[float(narrative.value), *table_frr],
                        evidence=[narrative.evidence],
                        resolution="unresolved",
                    )
                )
        return conflicts

    def _compile_cases(
        self,
        extraction: GenericPaperExtraction,
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        globals_ = extraction.global_field_map()
        temperature = float(
            globals_["sintering_temperature_c"].value
        )
        pressure = float(
            globals_["transmembrane_pressure_bar"].value
        )
        narrative = globals_.get(
            "narrative_chemical_frr_lower_bound_pct"
        )
        narrative_value = (
            float(narrative.value)
            if narrative and is_reported_numeric(narrative)
            else None
        )
        cases: list[dict[str, Any]] = []
        evidence: dict[str, Any] = {}
        for record in extraction.records:
            fields = record.field_map()
            j0 = float(fields["initial_water_flux_l_m2_h"].value)
            jp = float(
                fields["physical_cleaned_flux_l_m2_h"].value
            )
            jc = float(
                fields["chemical_cleaned_flux_l_m2_h"].value
            )
            code = record.record_id.replace("-1300C", "")
            case = {
                "mix_id": f"{code}-{temperature:g}C",
                "sample_code": code,
                "al2o3_sio2_molar_ratio": float(
                    fields["al2o3_sio2_molar_ratio"].value
                ),
                "gt_wt_pct": float(fields["gt_wt_pct"].value),
                "fa_wt_pct": float(fields["fa_wt_pct"].value),
                "ba_wt_pct": float(fields["ba_wt_pct"].value),
                "total_waste_wt_pct": (
                    float(fields["gt_wt_pct"].value)
                    + float(fields["fa_wt_pct"].value)
                ),
                "starch_phr": float(fields["starch_phr"].value),
                "sintering_temperature_c": temperature,
                "transmembrane_pressure_bar": pressure,
                "initial_water_flux_l_m2_h": j0,
                "steady_flux_l_m2_h": float(
                    fields["steady_flux_l_m2_h"].value
                ),
                "physical_cleaned_flux_l_m2_h": jp,
                "chemical_cleaned_flux_l_m2_h": jc,
                "physical_frr_pct": jp / j0 * 100,
                "chemical_frr_pct": jc / j0 * 100,
                "chemical_frr_narrative_lower_bound_pct": (
                    narrative_value
                ),
                "oil_rejection_lower_bound_pct": float(
                    fields["oil_rejection_lower_bound_pct"].value
                ),
            }
            cases.append(case)
            for name, datum in fields.items():
                evidence[
                    f"records.{case['mix_id']}.{name}"
                ] = datum.evidence
        for name, datum in globals_.items():
            evidence[f"global.{name}"] = datum.evidence
        return cases, evidence

    def _downstream(
        self,
        cases: list[dict[str, Any]],
        extraction: GenericPaperExtraction,
    ) -> dict[str, Any]:
        bundle = BackgroundFactorService(
            self.project_root
            / "data/background_databases/derived"
            / "ecoinvent_3_10_cumulative_lcia_index.sqlite"
        ).resolve_profile("separation_membrane")
        if bundle.status != "resolved":
            raise RuntimeError(
                "Background factors require review: "
                + ", ".join(bundle.unresolved_factor_keys)
            )
        factors = bundle.factors_by_impact
        globals_ = extraction.global_field_map()
        support_mass = (
            float(globals_["support_areal_mass_min_kg_m2"].value)
            + float(
                globals_["support_areal_mass_max_kg_m2"].value
            )
        ) / 2
        scenario = GraphiteMembraneScenario(
            name="source_parameterized_screen",
            support_areal_mass_kg_m2=support_mass,
            firing_energy_kwh_per_kg_support=float(
                globals_[
                    "representative_firing_energy_kwh_per_kg"
                ].value
            ),
            pressure_bar=float(
                globals_["transmembrane_pressure_bar"].value
            ),
            lifetime_hours=1000.0,
        )
        rows: list[dict[str, Any]] = []
        for case in cases:
            per_m2 = impacts_per_m2(case, factors, scenario)
            per_m3 = impacts_per_m3_treated(
                case, factors, scenario
            )
            contributions = impact_contributions_per_m2(
                case, factors, scenario
            )
            rows.append(
                {
                    "mix_id": case["mix_id"],
                    "total_waste_wt_pct": case[
                        "total_waste_wt_pct"
                    ],
                    "steady_flux_l_m2_h": case[
                        "steady_flux_l_m2_h"
                    ],
                    "oil_rejection_lower_bound_pct": case[
                        "oil_rejection_lower_bound_pct"
                    ],
                    "qualified_rejection_ge_98": qualifies(case),
                    "impacts_per_m2": per_m2,
                    "impacts_per_m3_treated": per_m3,
                    "manufacturing_hotspots": {
                        impact: max(
                            contribution,
                            key=contribution.get,
                        )
                        for impact, contribution in contributions.items()
                    },
                }
            )
        qualified = [
            row for row in rows if row["qualified_rejection_ge_98"]
        ]
        reference = cases[0]
        lifetime_crossovers = {
            case["mix_id"]: {
                impact: required_lifetime_ratio_to_match(
                    case,
                    reference,
                    factors,
                    scenario,
                    impact_key=impact,
                )
                for impact in IMPACT_KEYS
            }
            for case in cases[1:]
        }
        return {
            "engine": "deterministic_separation_membrane_v0.2",
            "background_factors": (
                "ecoinvent 3.10 cumulative LCIA resolver"
            ),
            "background_factor_audit": compact_background_audit(bundle),
            "functional_units": [
                "1 m2 membrane",
                "1 m3 treated water at the reported rejection threshold",
            ],
            "scenario_parameters": {
                "support_areal_mass_kg_m2": support_mass,
                "firing_energy_kwh_per_kg_support": (
                    scenario.firing_energy_kwh_per_kg_support
                ),
                "pressure_bar": scenario.pressure_bar,
                "lifetime_hours": scenario.lifetime_hours,
            },
            "scenario_assumptions": [
                "graphite tailings and fly ash have cut-off upstream burden",
                "1000 h service lifetime is an explicit sensitivity baseline "
                "because the source does not report service lifetime",
                "unreported cleaning chemicals, module assembly and end of "
                "life are excluded",
            ],
            "case_results": rows,
            "decision": {
                "lowest_gwp_per_m2": min(
                    qualified,
                    key=lambda row: row["impacts_per_m2"]["gwp100"],
                )["mix_id"],
                "lowest_gwp_per_m3_treated": min(
                    qualified,
                    key=lambda row: row[
                        "impacts_per_m3_treated"
                    ]["gwp100"],
                )["mix_id"],
            },
            "required_lifetime_ratio_vs_first_case": lifetime_crossovers,
        }

    def compile_and_run(
        self,
        extraction: GenericPaperExtraction,
    ) -> PluginResult:
        missing = self._required_missing(extraction)
        unit_issues = self._unit_issues(extraction)
        basis_inferred = (
            extraction.replacement_basis != "mass"
            and self._mass_basis_supported_by_units(extraction)
        )
        if (
            extraction.replacement_basis != "mass"
            and not basis_inferred
        ):
            missing.append("replacement_basis=mass")
        if missing or unit_issues:
            return PluginResult(
                status="abstained",
                passport=None,
                downstream=None,
                abstention=Abstention(
                    stage="compile_passport",
                    reason_code="missing_or_incompatible_membrane_data",
                    message=(
                        "The membrane inventory cannot be compiled without "
                        "source-grounded formulation, flux, rejection, "
                        "pressure, support mass, and firing energy."
                    ),
                    missing_fields=missing,
                    review_items=unit_issues,
                ),
                review_items=unit_issues,
            )
        cases, evidence = self._compile_cases(extraction)
        conflicts = self._derive_conflicts(extraction, cases)
        globals_ = extraction.global_field_map()
        process_requirements = {
            name: (
                datum.value
                if datum.status == "reported"
                and datum.evidence.verified
                else None
            )
            for name, datum in globals_.items()
        }
        unresolved = [
            conflict.field_name
            for conflict in conflicts
            if conflict.resolution == "unresolved"
        ]
        unresolved.extend(
            [
                "membrane service lifetime",
                "cleaning chemical inventory",
                "module assembly energy",
                "end-of-life inventory",
            ]
        )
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
                or "solid-waste ceramic membrane production"
            ),
            target_product=(
                extraction.target_product or "ceramic membrane"
            ),
            replaced_material=extraction.replaced_material,
            replacement_basis="mass",
            functional_unit=(
                extraction.functional_unit
                or "1 m2 membrane and 1 m3 treated water"
            ),
            foreground_cases=cases,
            process_requirements=process_requirements,
            performance_observations=cases,
            system_boundary={
                "manufacturing": "materials and firing",
                "operation": "ideal hydraulic pumping",
                "excluded_when_unreported": [
                    "cleaning chemicals",
                    "module assembly",
                    "end of life",
                ],
            },
            allocation={
                "mode": "cut_off_screening_baseline",
                "authority": "explicit deterministic scenario",
            },
            unresolved_fields=sorted(set(unresolved)),
            conflicts=conflicts,
            field_evidence=evidence,
            data_status="model_extracted_source_grounded_with_conflicts",
        )
        downstream = self._downstream(cases, extraction)
        review_items = [
            f"unresolved: {item}"
            for item in passport.unresolved_fields
        ]
        if basis_inferred:
            review_items.append(
                "replacement mass basis was deterministically inferred "
                "from source-reported wt% units and 100% composition closure"
            )
        return PluginResult(
            status="needs_review",
            passport=passport,
            downstream=downstream,
            abstention=None,
            review_items=review_items,
        )
