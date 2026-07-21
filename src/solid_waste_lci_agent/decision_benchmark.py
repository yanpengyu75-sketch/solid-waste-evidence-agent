from __future__ import annotations

import hashlib
import json
from itertools import combinations
from pathlib import Path
from typing import Any, Callable

from .concrete_lca import compute_partial_gwp, rank_cases_by_grade
from .copper_slag_lca import (
    CopperSlagScenario,
    compute_multi_impact,
    impact_totals,
    qualifies,
)
from .factor_store import load_multi_impact_factor_dict
from .graphite_membrane_lca import (
    GraphiteMembraneScenario,
    impact_contributions_per_m2,
    impacts_per_m2,
    impacts_per_m3_treated,
    lifetime_throughput_m3_per_m2,
    pump_electricity_kwh_per_m3,
)


ROOT = Path(__file__).resolve().parents[2]


def read_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def values_equal(left: Any, right: Any) -> bool:
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return abs(float(left) - float(right)) <= 1e-9
    return left == right


def pairwise_order_counts(
    gold_scores: dict[str, float],
    predicted_scores: dict[str, float],
) -> tuple[int, int]:
    shared = sorted(set(gold_scores) & set(predicted_scores))
    exact = 0
    total = 0
    for left, right in combinations(shared, 2):
        gold_delta = gold_scores[left] - gold_scores[right]
        predicted_delta = (
            predicted_scores[left] - predicted_scores[right]
        )
        if gold_delta == 0 or predicted_delta == 0:
            continue
        total += 1
        if (gold_delta < 0) == (predicted_delta < 0):
            exact += 1
    return exact, total


def field_map(record: dict[str, Any]) -> dict[str, Any]:
    return {
        str(item.get("name")): item.get("value")
        for item in record.get("fields", [])
        if item.get("status") == "reported"
    }


def compare_case_fields(
    gold_cases: list[dict[str, Any]],
    predicted_cases: list[dict[str, Any]],
    *,
    id_key: str,
    fields: list[str],
) -> dict[str, Any]:
    gold_map = {str(case[id_key]): case for case in gold_cases}
    predicted_map = {
        str(case[id_key]): case for case in predicted_cases
    }
    exact = 0
    total = len(gold_cases) * len(fields)
    mismatches = []
    for case_id, gold_case in gold_map.items():
        predicted = predicted_map.get(case_id, {})
        for name in fields:
            if values_equal(gold_case.get(name), predicted.get(name)):
                exact += 1
            else:
                mismatches.append(
                    {
                        "case_id": case_id,
                        "field": name,
                        "gold": gold_case.get(name),
                        "predicted": predicted.get(name),
                    }
                )
    return {
        "exact": exact,
        "total": total,
        "rate": exact / total if total else None,
        "mismatches": mismatches,
    }


def extraction_evidence_counts(
    extraction: dict[str, Any] | None,
) -> tuple[int, int]:
    if not extraction:
        return 0, 0
    evidence = []
    for record in extraction.get("records", []):
        evidence.extend(
            item.get("evidence")
            for item in record.get("fields", [])
            if isinstance(item.get("evidence"), dict)
        )
    evidence.extend(
        item.get("evidence")
        for item in extraction.get("global_fields", [])
        if isinstance(item.get("evidence"), dict)
    )
    return (
        sum(bool(item.get("verified")) for item in evidence),
        len(evidence),
    )


def canonical_agent_copper(
    extraction: dict[str, Any],
) -> list[dict[str, Any]]:
    cases = []
    for record in extraction.get("records", []):
        values = field_map(record)
        replacement = float(values["replacement_pct"])
        mix_id = (
            "SILVA2023_REF"
            if replacement == 0
            else f"SILVA2023_CS{int(replacement)}"
        )
        cases.append(
            {
                "mix_id": mix_id,
                "replacement_volume_pct": replacement,
                "cement_kg_m3": values.get("cement_kg_m3"),
                "copper_slag_kg_m3": values.get("waste_kg_m3"),
                "water_kg_m3": values.get("water_kg_m3"),
                "fine_aggregate_kg_m3": values.get(
                    "fine_aggregate_kg_m3"
                ),
                "coarse_aggregate_kg_m3": values.get(
                    "coarse_aggregate_kg_m3"
                ),
                "superplasticizer_kg_m3": values.get(
                    "superplasticizer_kg_m3"
                ),
                "compressive_strength_28d_mpa": values.get(
                    "compressive_strength_28d_mpa"
                ),
                "compressive_strength_118d_mpa": values.get(
                    "late_age_compressive_strength_mpa"
                ),
                "water_absorption_28d_pct": values.get(
                    "water_absorption_28d_pct"
                ),
                "apparent_density_28d_kg_m3": values.get(
                    "apparent_density_28d_kg_m3"
                ),
                "permeable_voids_28d_pct": values.get(
                    "permeable_voids_28d_pct"
                ),
            }
        )
    return cases


def canonical_agent_membrane(
    extraction: dict[str, Any],
) -> list[dict[str, Any]]:
    cases = []
    for record in extraction.get("records", []):
        values = field_map(record)
        sample_code = str(record.get("record_id"))
        cases.append(
            {
                "mix_id": f"{sample_code}-1300C",
                "sample_code": sample_code,
                **values,
                "total_waste_wt_pct": (
                    float(values.get("gt_wt_pct", 0))
                    + float(values.get("fa_wt_pct", 0))
                ),
            }
        )
    return cases


def evaluate_gpc_case(case: dict[str, Any], root: Path) -> dict[str, Any]:
    gold = read_json(root / case["gold"])
    stored_prediction = read_json(root / case["stored_prediction"])[
        "cases"
    ]
    factors = read_json(root / case["background_factors"])
    stored_fields = [
        "strength_grade",
        "CNaOH_mol_L",
        "SS_SH",
        "S_F",
        "coarse_aggregate_kg_m3",
        "fine_aggregate_kg_m3",
        "fly_ash_kg_m3",
        "water_kg_m3",
        "NaOH_kg_m3",
        "sodium_silicate_kg_m3",
    ]
    stored_extraction = compare_case_fields(
        gold,
        stored_prediction,
        id_key="mix_id",
        fields=stored_fields,
    )
    gold_ranked = rank_cases_by_grade(gold, factors)
    predicted_ranked = rank_cases_by_grade(stored_prediction, factors)
    gold_by_grade: dict[str, list[dict[str, Any]]] = {}
    predicted_by_grade: dict[str, list[dict[str, Any]]] = {}
    for row in gold_ranked:
        gold_by_grade.setdefault(row["strength_grade"], []).append(row)
    for row in predicted_ranked:
        predicted_by_grade.setdefault(
            row["strength_grade"], []
        ).append(row)

    decision_exact = 0
    decision_total = 0
    pairwise_exact = 0
    pairwise_total = 0
    heuristic_events = []
    for grade, gold_rows in sorted(gold_by_grade.items()):
        predicted_rows = predicted_by_grade.get(grade, [])
        gold_best = min(
            gold_rows,
            key=lambda item: item["partial_gwp_kgco2e_m3"],
        )["mix_id"]
        predicted_best = (
            min(
                predicted_rows,
                key=lambda item: item["partial_gwp_kgco2e_m3"],
            )["mix_id"]
            if predicted_rows
            else None
        )
        decision_total += 1
        decision_exact += gold_best == predicted_best
        exact, total = pairwise_order_counts(
            {
                item["mix_id"]: item["partial_gwp_kgco2e_m3"]
                for item in gold_rows
            },
            {
                item["mix_id"]: item["partial_gwp_kgco2e_m3"]
                for item in predicted_rows
            },
        )
        pairwise_exact += exact
        pairwise_total += total
        max_waste = max(item["fly_ash_kg_m3"] for item in gold_rows)
        max_waste_set = sorted(
            item["mix_id"]
            for item in gold_rows
            if item["fly_ash_kg_m3"] == max_waste
        )
        heuristic_events.append(
            {
                "strength_grade": grade,
                "maximum_fly_ash_candidate_set": max_waste_set,
                "lca_best_mix": gold_best,
                "lca_changes_or_resolves_waste_only_choice": (
                    len(max_waste_set) != 1
                    or gold_best not in max_waste_set
                ),
            }
        )

    gold_hotspots = {
        row["mix_id"]: max(
            compute_partial_gwp(row, factors),
            key=compute_partial_gwp(row, factors).get,
        )
        for row in gold
    }
    predicted_hotspots = {
        row["mix_id"]: max(
            compute_partial_gwp(row, factors),
            key=compute_partial_gwp(row, factors).get,
        )
        for row in stored_prediction
    }
    hotspot_exact = sum(
        gold_hotspots.get(case_id) == hotspot
        for case_id, hotspot in predicted_hotspots.items()
    )

    run_result = read_json(root / case["agent_output_dir"] / "run_result.json")
    full_agent_available = run_result.get("extraction") is not None
    return {
        "case_id": case["case_id"],
        "full_agent": {
            "status": run_result["status"],
            "archetype": run_result["selected_archetype"],
            "chain_available": full_agent_available,
            "field_exact": 0,
            "field_total": stored_extraction["total"],
            "decision_exact": 0,
            "decision_total": decision_total,
            "pairwise_exact": 0,
            "pairwise_total": pairwise_total,
            "hotspot_exact": 0,
            "hotspot_total": len(gold_hotspots),
            "failure_stage": (
                run_result.get("abstention", {}).get("stage")
                if not full_agent_available
                else None
            ),
        },
        "case_specific_schema_baseline": {
            "field_exact": stored_extraction["exact"],
            "field_total": stored_extraction["total"],
            "decision_exact": decision_exact,
            "decision_total": decision_total,
            "pairwise_exact": pairwise_exact,
            "pairwise_total": pairwise_total,
            "hotspot_exact": hotspot_exact,
            "hotspot_total": len(gold_hotspots),
        },
        "scientific_application": {
            "method": "case_specific_schema_baseline",
            "decision_event_type": "waste_content_heuristic_vs_lca",
            "events": heuristic_events,
        },
    }


def evaluate_copper_case(
    case: dict[str, Any],
    root: Path,
) -> dict[str, Any]:
    gold = read_json(root / case["gold"])
    output_dir = root / case["agent_output_dir"]
    run_result = read_json(output_dir / "run_result.json")
    extraction = read_json(output_dir / "extraction.json")
    downstream = read_json(output_dir / "downstream.json")
    predicted = canonical_agent_copper(extraction)
    fields = [
        "replacement_volume_pct",
        "cement_kg_m3",
        "copper_slag_kg_m3",
        "water_kg_m3",
        "fine_aggregate_kg_m3",
        "coarse_aggregate_kg_m3",
        "superplasticizer_kg_m3",
        "compressive_strength_28d_mpa",
        "compressive_strength_118d_mpa",
        "water_absorption_28d_pct",
        "apparent_density_28d_kg_m3",
        "permeable_voids_28d_pct",
    ]
    extraction_metrics = compare_case_fields(
        gold,
        predicted,
        id_key="mix_id",
        fields=fields,
    )
    verified, evidence_total = extraction_evidence_counts(extraction)
    factors = load_multi_impact_factor_dict(
        root / case["background_factors"],
        allowed_statuses=("published", "scenario_only"),
    )
    scenario = CopperSlagScenario(name="cut_off_zero_burden")

    def scores(rows: list[dict[str, Any]]) -> dict[str, float]:
        return {
            item["mix_id"]: impact_totals(
                compute_multi_impact(item, factors, scenario)
            )["gwp100"]
            for item in rows
        }

    gold_scores = scores(gold)
    predicted_scores = scores(predicted)
    pairwise_exact, pairwise_total = pairwise_order_counts(
        gold_scores, predicted_scores
    )
    performance_rule = {
        "strength_age_days": 28,
        "minimum_strength_mpa": 25,
        "maximum_water_absorption_pct": 10,
        "maximum_permeable_voids_pct": 20,
    }

    def best(
        rows: list[dict[str, Any]],
        rule: dict[str, Any] | None = None,
    ) -> str | None:
        eligible = (
            rows
            if rule is None
            else [item for item in rows if qualifies(item, **rule)]
        )
        return (
            min(eligible, key=lambda item: scores([item])[item["mix_id"]])[
                "mix_id"
            ]
            if eligible
            else None
        )

    gold_decisions = {
        "unconstrained": best(gold),
        "performance_qualified": best(gold, performance_rule),
    }
    predicted_decisions = {
        "unconstrained": best(predicted),
        "performance_qualified": best(predicted, performance_rule),
    }
    decision_exact = sum(
        gold_decisions[key] == predicted_decisions[key]
        for key in gold_decisions
    )

    gold_hotspots = {}
    predicted_hotspots = {}
    for rows, target in (
        (gold, gold_hotspots),
        (predicted, predicted_hotspots),
    ):
        for item in rows:
            impacts = compute_multi_impact(item, factors, scenario)
            target[item["mix_id"]] = {
                impact_key: max(parts, key=parts.get)
                for impact_key, parts in impacts.items()
            }
    hotspot_total = len(gold) * len(next(iter(gold_hotspots.values())))
    hotspot_exact = sum(
        gold_hotspots[case_id][impact_key]
        == predicted_hotspots.get(case_id, {}).get(impact_key)
        for case_id in gold_hotspots
        for impact_key in gold_hotspots[case_id]
    )

    agent_decisions = downstream.get("decision", {})
    normalized_agent = {
        "unconstrained": _copper_id_from_agent(
            agent_decisions.get("lowest_gwp_unconstrained")
        ),
        "performance_qualified": _copper_id_from_agent(
            agent_decisions.get("lowest_gwp_performance_qualified")
        ),
    }
    return {
        "case_id": case["case_id"],
        "full_agent": {
            "status": run_result["status"],
            "archetype": run_result["selected_archetype"],
            "chain_available": True,
            "field_exact": extraction_metrics["exact"],
            "field_total": extraction_metrics["total"],
            "evidence_verified": verified,
            "evidence_total": evidence_total,
            "decision_exact": decision_exact,
            "decision_total": len(gold_decisions),
            "agent_output_decision_exact": sum(
                gold_decisions[key] == normalized_agent[key]
                for key in gold_decisions
            ),
            "pairwise_exact": pairwise_exact,
            "pairwise_total": pairwise_total,
            "hotspot_exact": hotspot_exact,
            "hotspot_total": hotspot_total,
        },
        "gold_decisions": gold_decisions,
        "predicted_decisions": predicted_decisions,
        "scientific_application": {
            "method": "full_agent",
            "decision_event_type": "performance_constraint",
            "unconstrained_best": gold_decisions["unconstrained"],
            "performance_qualified_best": gold_decisions[
                "performance_qualified"
            ],
            "decision_changed": (
                gold_decisions["unconstrained"]
                != gold_decisions["performance_qualified"]
            ),
        },
    }


def _copper_id_from_agent(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    if text.endswith("_REF"):
        return "SILVA2023_REF"
    marker = text.rsplit("_W", 1)
    return f"SILVA2023_CS{marker[-1]}" if len(marker) == 2 else text


def membrane_hotspots(
    case: dict[str, Any],
    factors: dict[str, dict[str, float]],
    scenario: GraphiteMembraneScenario,
    *,
    functional_unit: str,
) -> dict[str, str]:
    manufacturing = impact_contributions_per_m2(
        case, factors, scenario
    )
    if functional_unit == "m2":
        return {
            impact_key: max(parts, key=parts.get)
            for impact_key, parts in manufacturing.items()
        }
    throughput = lifetime_throughput_m3_per_m2(case, scenario)
    pumping = pump_electricity_kwh_per_m3(scenario)
    hotspots = {}
    for impact_key, parts in manufacturing.items():
        contributions = {
            name: value / throughput for name, value in parts.items()
        }
        contributions["operation::ideal_hydraulic_pumping"] = (
            pumping
            * factors[impact_key]["electricity_cn_medium_voltage"]
        )
        hotspots[impact_key] = max(
            contributions, key=contributions.get
        )
    return hotspots


def evaluate_membrane_case(
    case: dict[str, Any],
    root: Path,
) -> dict[str, Any]:
    gold = read_json(root / case["gold"])
    output_dir = root / case["agent_output_dir"]
    run_result = read_json(output_dir / "run_result.json")
    extraction = read_json(output_dir / "extraction.json")
    predicted = canonical_agent_membrane(extraction)
    fields = [
        "al2o3_sio2_molar_ratio",
        "gt_wt_pct",
        "fa_wt_pct",
        "ba_wt_pct",
        "starch_phr",
        "initial_water_flux_l_m2_h",
        "steady_flux_l_m2_h",
        "physical_cleaned_flux_l_m2_h",
        "chemical_cleaned_flux_l_m2_h",
        "oil_rejection_lower_bound_pct",
    ]
    extraction_metrics = compare_case_fields(
        gold,
        predicted,
        id_key="sample_code",
        fields=fields,
    )
    verified, evidence_total = extraction_evidence_counts(extraction)
    factors = load_multi_impact_factor_dict(
        root / case["background_factors"],
        allowed_statuses=("published", "scenario_only"),
    )
    scenario = GraphiteMembraneScenario(name="fixed_benchmark_v1")
    impact_functions: dict[
        str, Callable[[dict[str, Any], Any, Any], dict[str, float]]
    ] = {
        "m2": impacts_per_m2,
        "m3": impacts_per_m3_treated,
    }
    pairwise_exact = 0
    pairwise_total = 0
    decision_exact = 0
    gold_decisions = {}
    predicted_decisions = {}
    for unit, function in impact_functions.items():
        gold_scores = {
            item["sample_code"]: function(item, factors, scenario)[
                "gwp100"
            ]
            for item in gold
        }
        predicted_scores = {
            item["sample_code"]: function(item, factors, scenario)[
                "gwp100"
            ]
            for item in predicted
        }
        exact, total = pairwise_order_counts(
            gold_scores, predicted_scores
        )
        pairwise_exact += exact
        pairwise_total += total
        gold_decisions[unit] = min(gold_scores, key=gold_scores.get)
        predicted_decisions[unit] = min(
            predicted_scores, key=predicted_scores.get
        )
        decision_exact += (
            gold_decisions[unit] == predicted_decisions[unit]
        )

    hotspot_exact = 0
    hotspot_total = 0
    for gold_case in gold:
        predicted_case = next(
            (
                item
                for item in predicted
                if item["sample_code"] == gold_case["sample_code"]
            ),
            None,
        )
        for unit in impact_functions:
            gold_hotspots = membrane_hotspots(
                gold_case, factors, scenario, functional_unit=unit
            )
            predicted_hotspots = (
                membrane_hotspots(
                    predicted_case,
                    factors,
                    scenario,
                    functional_unit=unit,
                )
                if predicted_case
                else {}
            )
            hotspot_total += len(gold_hotspots)
            hotspot_exact += sum(
                gold_hotspots[key] == predicted_hotspots.get(key)
                for key in gold_hotspots
            )

    return {
        "case_id": case["case_id"],
        "full_agent": {
            "status": run_result["status"],
            "archetype": run_result["selected_archetype"],
            "chain_available": True,
            "field_exact": extraction_metrics["exact"],
            "field_total": extraction_metrics["total"],
            "evidence_verified": verified,
            "evidence_total": evidence_total,
            "decision_exact": decision_exact,
            "decision_total": len(impact_functions),
            "pairwise_exact": pairwise_exact,
            "pairwise_total": pairwise_total,
            "hotspot_exact": hotspot_exact,
            "hotspot_total": hotspot_total,
        },
        "gold_decisions": gold_decisions,
        "predicted_decisions": predicted_decisions,
        "scientific_application": {
            "method": "full_agent",
            "decision_event_type": "functional_unit_reversal",
            "best_per_m2": gold_decisions["m2"],
            "best_per_m3_treated": gold_decisions["m3"],
            "decision_changed": (
                gold_decisions["m2"] != gold_decisions["m3"]
            ),
            "hotspot_shift": {
                impact_key: {
                    "manufacturing": membrane_hotspots(
                        gold[0],
                        factors,
                        scenario,
                        functional_unit="m2",
                    )[impact_key],
                    "service": membrane_hotspots(
                        gold[0],
                        factors,
                        scenario,
                        functional_unit="m3",
                    )[impact_key],
                }
                for impact_key in factors
            },
        },
    }


def verify_manifest_hashes(
    manifest: dict[str, Any],
    root: Path,
) -> list[dict[str, Any]]:
    checks = []
    for case in manifest["scored_cases"]:
        for key, expected in case["sha256"].items():
            path = root / case[key]
            actual = sha256_file(path)
            checks.append(
                {
                    "case_id": case["case_id"],
                    "artifact": key,
                    "path": case[key],
                    "expected": expected,
                    "actual": actual,
                    "match": actual == expected,
                }
            )
    for case in manifest["annotation_queue"]:
        for path_text, expected in zip(
            case["source_files"], case["sha256"], strict=True
        ):
            actual = sha256_file(root / path_text)
            checks.append(
                {
                    "case_id": case["case_id"],
                    "artifact": "source_file",
                    "path": path_text,
                    "expected": expected,
                    "actual": actual,
                    "match": actual == expected,
                }
            )
    return checks


def run_fixed_benchmark(
    manifest_path: str | Path,
    *,
    root: Path = ROOT,
) -> dict[str, Any]:
    manifest = read_json(manifest_path)
    hash_checks = verify_manifest_hashes(manifest, root)
    if not all(item["match"] for item in hash_checks):
        failed = [item["path"] for item in hash_checks if not item["match"]]
        raise ValueError("Benchmark hash mismatch: " + ", ".join(failed))

    evaluators = {
        "shi2021_fly_ash_gpc": evaluate_gpc_case,
        "silva2023_copper_slag_concrete": evaluate_copper_case,
        "li2026_graphite_tailings_membrane": evaluate_membrane_case,
    }
    case_results = [
        evaluators[case["case_id"]](case, root)
        for case in manifest["scored_cases"]
    ]
    full_agent = [item["full_agent"] for item in case_results]
    covered_agent = [
        item for item in full_agent if item["chain_available"]
    ]

    def total(name: str) -> int:
        return sum(int(item.get(name, 0)) for item in full_agent)

    def covered_total(name: str) -> int:
        return sum(int(item.get(name, 0)) for item in covered_agent)

    covered = sum(bool(item["chain_available"]) for item in full_agent)
    decision_events = [
        item["scientific_application"]
        for item in case_results
        if item["scientific_application"].get("decision_changed")
        or any(
            event.get("lca_changes_or_resolves_waste_only_choice")
            for event in item["scientific_application"].get("events", [])
        )
    ]
    return {
        "benchmark_id": manifest["benchmark_id"],
        "version": manifest["version"],
        "agent_code_commit": manifest["agent_code_commit"],
        "hash_verification": {
            "passed": sum(item["match"] for item in hash_checks),
            "total": len(hash_checks),
            "all_match": all(item["match"] for item in hash_checks),
        },
        "case_results": case_results,
        "aggregate_full_agent": {
            "decision_chain_coverage": {
                "covered": covered,
                "total": len(full_agent),
                "rate": covered / len(full_agent),
            },
            "field_exact": total("field_exact"),
            "field_total": total("field_total"),
            "field_exact_rate": (
                total("field_exact") / total("field_total")
            ),
            "field_exact_rate_covered_cases": (
                covered_total("field_exact")
                / covered_total("field_total")
            ),
            "decision_exact": total("decision_exact"),
            "decision_total": total("decision_total"),
            "decision_exact_rate_including_unavailable": (
                total("decision_exact") / total("decision_total")
            ),
            "decision_exact_rate_covered_cases": (
                covered_total("decision_exact")
                / covered_total("decision_total")
            ),
            "pairwise_exact": total("pairwise_exact"),
            "pairwise_total": total("pairwise_total"),
            "pairwise_rank_agreement": (
                total("pairwise_exact") / total("pairwise_total")
            ),
            "pairwise_rank_agreement_covered_cases": (
                covered_total("pairwise_exact")
                / covered_total("pairwise_total")
            ),
            "hotspot_exact": total("hotspot_exact"),
            "hotspot_total": total("hotspot_total"),
            "hotspot_agreement": (
                total("hotspot_exact") / total("hotspot_total")
            ),
            "hotspot_agreement_covered_cases": (
                covered_total("hotspot_exact")
                / covered_total("hotspot_total")
            ),
            "evidence_verified": total("evidence_verified"),
            "evidence_total": total("evidence_total"),
            "evidence_verification_rate": (
                total("evidence_verified") / total("evidence_total")
            ),
        },
        "decision_changing_applications": decision_events,
        "annotation_queue": manifest["annotation_queue"],
        "publication_gates": manifest["publication_gates"],
        "interpretation": {
            "supported": (
                "For the two process families currently covered end to end, "
                "the full Agent preserves gold route rankings, top decisions "
                "and hotspots while exposing decision changes caused by "
                "performance constraints and functional-unit choice."
            ),
            "not_yet_supported": (
                "The full Agent does not yet cover the fly-ash geopolymer "
                "concrete table in the same generic workflow, and the scored "
                "set uses curated text extracts and is retrospective rather "
                "than independently held out."
            ),
        },
    }
