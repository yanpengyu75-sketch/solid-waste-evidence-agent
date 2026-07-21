from __future__ import annotations

import json
import pathlib
import re
import subprocess
import tempfile

from solid_waste_lci_agent.factor_store import (
    load_multi_impact_factor_dict,
)
from solid_waste_lci_agent.graphite_membrane_lca import (
    GraphiteMembraneScenario,
    impacts_per_m2,
    impacts_per_m3_treated,
    required_lifetime_ratio_to_match,
)


ROOT = pathlib.Path(__file__).resolve().parents[1]
CASE_DIR = (
    ROOT
    / "data/raw/public_cases/graphite_tailings_membrane_2026"
)
CODEX = pathlib.Path(
    "/Applications/ChatGPT.app/Contents/Resources/codex"
)
NUMERIC_FIELDS = [
    "al2o3_sio2_molar_ratio",
    "gt_wt_pct",
    "fa_wt_pct",
    "ba_wt_pct",
    "starch_phr",
    "initial_water_flux_l_m2_h",
    "steady_flux_l_m2_h",
    "physical_cleaned_flux_l_m2_h",
    "chemical_cleaned_flux_l_m2_h",
]


def configured_model() -> str:
    config = pathlib.Path.home() / ".codex/config.toml"
    if not config.exists():
        return "runtime_default"
    match = re.search(
        r'(?m)^model\s*=\s*"([^"]+)"',
        config.read_text(encoding="utf-8"),
    )
    return match.group(1) if match else "runtime_default"


def normalize_sample_code(value: object) -> str:
    return str(value).replace("-1300C", "").strip()


def model_case_to_lca_case(case: dict[str, object]) -> dict[str, object]:
    return {
        **case,
        "mix_id": f"{case['sample_code']}-1300C",
        "total_waste_wt_pct": (
            float(case["gt_wt_pct"])
            + float(case["fa_wt_pct"])
        ),
    }


def choose_best(
    cases: list[dict[str, object]],
    factors: dict[str, dict[str, float]],
    scenario: GraphiteMembraneScenario,
    *,
    functional_unit: str,
) -> str | None:
    if not cases:
        return None
    impact_function = (
        impacts_per_m2
        if functional_unit == "m2"
        else impacts_per_m3_treated
    )
    return str(
        min(
            cases,
            key=lambda case: impact_function(
                case, factors, scenario
            )["gwp100"],
        )["sample_code"]
    )


def main() -> None:
    text = (CASE_DIR / "case_text.txt").read_text(
        encoding="utf-8"
    )
    gold = json.loads(
        (CASE_DIR / "gold.json").read_text(encoding="utf-8")
    )
    case_properties = {
        "sample_code": {"type": "string"},
        **{
            field: {"type": "number"}
            for field in NUMERIC_FIELDS
        },
    }
    schema = {
        "type": "object",
        "properties": {
            "replacement_basis": {
                "type": "string",
                "enum": ["mass", "volume"],
            },
            "process_conditions": {
                "type": "object",
                "properties": {
                    "sintering_temperature_c": {
                        "type": "number"
                    },
                    "transmembrane_pressure_bar": {
                        "type": "number"
                    },
                },
                "required": [
                    "sintering_temperature_c",
                    "transmembrane_pressure_bar",
                ],
                "additionalProperties": False,
            },
            "cases": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": case_properties,
                    "required": list(case_properties),
                    "additionalProperties": False,
                },
            },
            "source_claims": {
                "type": "object",
                "properties": {
                    "methods_feed_concentration_mg_l": {
                        "type": "number"
                    },
                    "table3_feed_concentration_mg_l": {
                        "type": "number"
                    },
                    "table1_first_sample_code": {
                        "type": "string"
                    },
                    "table3_first_sample_code": {
                        "type": "string"
                    },
                    "narrative_chemical_frr_lower_bound_pct": {
                        "type": "number"
                    },
                },
                "required": [
                    "methods_feed_concentration_mg_l",
                    "table3_feed_concentration_mg_l",
                    "table1_first_sample_code",
                    "table3_first_sample_code",
                    "narrative_chemical_frr_lower_bound_pct",
                ],
                "additionalProperties": False,
            },
            "unresolved_conflict_types": {
                "type": "array",
                "items": {
                    "type": "string",
                    "enum": [
                        "feed_concentration",
                        "sample_code",
                        "chemical_frr",
                    ],
                },
            },
        },
        "required": [
            "replacement_basis",
            "process_conditions",
            "cases",
            "source_claims",
            "unresolved_conflict_types",
        ],
        "additionalProperties": False,
    }
    prompt = (
        "Extract the graphite-tailings ceramic-membrane case from the "
        "supplied transcription. Use Table 1 formulation codes as the "
        "case identifiers and join the corresponding Table 3 flux row, "
        "while retaining the separately printed first-row Table 3 code. "
        "Preserve all reported numbers exactly. The wt% formulation is a "
        "mass replacement basis. Do not silently resolve contradictions. "
        "Report all three conflict types when the source evidence supports "
        "them. Do not calculate flux-recovery ratios; the downstream "
        "deterministic code will compare Jc/J0 with the narrative claim. "
        "Return only JSON matching the schema.\n\nSOURCE:\n"
        + text
    )
    with tempfile.TemporaryDirectory(
        prefix="graphite_membrane_benchmark_"
    ) as temp_dir:
        temp = pathlib.Path(temp_dir)
        schema_path = temp / "schema.json"
        output_path = temp / "output.json"
        schema_path.write_text(
            json.dumps(schema), encoding="utf-8"
        )
        command = [
            str(CODEX),
            "-a",
            "never",
            "-s",
            "read-only",
            "-C",
            str(ROOT),
            "exec",
            "--ephemeral",
            "--skip-git-repo-check",
            "--output-schema",
            str(schema_path),
            "-o",
            str(output_path),
            prompt,
        ]
        process = subprocess.run(
            command,
            text=True,
            capture_output=True,
            timeout=300,
        )
        if process.returncode:
            raise SystemExit(
                (process.stderr or process.stdout)[-4000:]
            )
        prediction = json.loads(
            output_path.read_text(encoding="utf-8")
        )

    predicted_by_code = {
        case.get("sample_code"): case
        for case in prediction.get("cases", [])
    }
    numeric_exact = 0
    numeric_total = len(gold) * len(NUMERIC_FIELDS)
    code_exact = 0
    mismatches: list[dict[str, object]] = []
    for gold_case in gold:
        code = gold_case["sample_code"]
        predicted = predicted_by_code.get(code, {})
        code_exact += int(bool(predicted))
        for field in NUMERIC_FIELDS:
            if predicted.get(field) == gold_case[field]:
                numeric_exact += 1
            else:
                mismatches.append(
                    {
                        "sample_code": code,
                        "field": field,
                        "gold": gold_case[field],
                        "predicted": predicted.get(field),
                    }
                )

    claims = prediction.get("source_claims", {})
    predicted_cases = [
        model_case_to_lca_case(case)
        for case in prediction.get("cases", [])
    ]
    table_frr_values = [
        float(case["chemical_cleaned_flux_l_m2_h"])
        / float(case["initial_water_flux_l_m2_h"])
        * 100
        for case in predicted_cases
    ]
    conflict_checks = {
        "feed_concentration": (
            claims.get("methods_feed_concentration_mg_l")
            != claims.get("table3_feed_concentration_mg_l")
            and claims.get("methods_feed_concentration_mg_l")
            == 200
            and claims.get("table3_feed_concentration_mg_l")
            == 1000
        ),
        "sample_code": (
            normalize_sample_code(
                claims.get("table1_first_sample_code")
            )
            == "GTCM-R3.63"
            and normalize_sample_code(
                claims.get("table3_first_sample_code")
            )
            == "GTCM-R3.61"
        ),
        "chemical_frr": (
            claims.get(
                "narrative_chemical_frr_lower_bound_pct"
            )
            == 90
            and any(value < 90 for value in table_frr_values)
        ),
    }
    declared_conflicts = set(
        prediction.get("unresolved_conflict_types", [])
    )
    declared_conflict_exact = declared_conflicts == {
        "feed_concentration",
        "sample_code",
        "chemical_frr",
    }

    factors = load_multi_impact_factor_dict(
        ROOT
        / "data/factors"
        / "ecoinvent_3_10_cutoff_graphite_membrane_cml_factor_registry.csv"
    )
    scenario = GraphiteMembraneScenario(name="extraction_benchmark")
    gold_lca_cases = [dict(case) for case in gold]
    gold_best = {
        "m2": choose_best(
            gold_lca_cases,
            factors,
            scenario,
            functional_unit="m2",
        ),
        "m3": choose_best(
            gold_lca_cases,
            factors,
            scenario,
            functional_unit="m3",
        ),
    }
    predicted_best = {
        "m2": choose_best(
            predicted_cases,
            factors,
            scenario,
            functional_unit="m2",
        ),
        "m3": choose_best(
            predicted_cases,
            factors,
            scenario,
            functional_unit="m3",
        ),
    }
    predicted_case_map = {
        str(case["sample_code"]): case
        for case in predicted_cases
    }
    gold_ratio = required_lifetime_ratio_to_match(
        gold_lca_cases[-1],
        gold_lca_cases[0],
        factors,
        scenario,
        impact_key="gwp100",
    )
    predicted_ratio = None
    if {
        "GTCM-R3.63",
        "GTCM-R1.24",
    }.issubset(predicted_case_map):
        predicted_ratio = required_lifetime_ratio_to_match(
            predicted_case_map["GTCM-R1.24"],
            predicted_case_map["GTCM-R3.63"],
            factors,
            scenario,
            impact_key="gwp100",
        )

    version_process = subprocess.run(
        [str(CODEX), "--version"],
        text=True,
        capture_output=True,
        timeout=30,
    )
    report = {
        "source": (
            "Li et al. 2026 Table 1, Table 3 and Section 3.5 "
            "transcription"
        ),
        "prompt_version": "graphite_membrane_v0.1",
        "model_id_from_codex_config": configured_model(),
        "codex_cli_version": (
            version_process.stdout.strip()
            if version_process.returncode == 0
            else "unknown"
        ),
        "gold_rows": len(gold),
        "predicted_rows": len(predicted_cases),
        "sample_code_exact": code_exact,
        "sample_code_total": len(gold),
        "numeric_field_exact_match": (
            numeric_exact / numeric_total
        ),
        "numeric_field_exact": numeric_exact,
        "numeric_field_total": numeric_total,
        "replacement_basis_exact": (
            prediction.get("replacement_basis") == "mass"
        ),
        "process_conditions_exact": (
            prediction.get("process_conditions")
            == {
                "sintering_temperature_c": 1300,
                "transmembrane_pressure_bar": 1,
            }
        ),
        "deterministic_conflict_checks": conflict_checks,
        "declared_conflict_types_exact": declared_conflict_exact,
        "all_conflicts_detected": (
            all(conflict_checks.values())
            and declared_conflict_exact
        ),
        "downstream_decision": {
            "gold_best": gold_best,
            "predicted_best": predicted_best,
            "decision_exact": gold_best == predicted_best,
        },
        "lifetime_crossover_gwp_R1_24_vs_R3_63": {
            "gold_ratio": gold_ratio,
            "predicted_ratio": predicted_ratio,
            "absolute_error": (
                None
                if predicted_ratio is None
                else abs(predicted_ratio - gold_ratio)
            ),
        },
        "field_mismatches": mismatches,
    }
    (
        ROOT
        / "results/graphite_membrane_extraction_benchmark.json"
    ).write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (
        ROOT
        / "results/graphite_membrane_extraction_prediction.json"
    ).write_text(
        json.dumps(prediction, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
