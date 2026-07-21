from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "results/generic_runs"


def load_run(name: str) -> dict:
    path = RUNS / name / "run_result.json"
    if not path.exists():
        raise FileNotFoundError(path)
    return json.loads(path.read_text(encoding="utf-8"))


def verified_record_evidence(run: dict) -> tuple[int, int]:
    fields = [
        field
        for record in run["extraction"]["records"]
        for field in record["fields"]
        if field["status"] in {"reported", "needs_review"}
    ]
    return (
        sum(field["evidence"]["verified"] for field in fields),
        len(fields),
    )


def formal_path_reads_gold() -> list[str]:
    paths = [
        ROOT / "src/solid_waste_lci_agent/generic_agent.py",
        ROOT / "src/solid_waste_lci_agent/archetypes.py",
        *sorted(
            (
                ROOT / "src/solid_waste_lci_agent/plugins"
            ).glob("*.py")
        ),
        ROOT / "scripts/run_generic_agent.py",
    ]
    return [
        str(path.relative_to(ROOT))
        for path in paths
        if "gold.json" in path.read_text(encoding="utf-8")
    ]


def main() -> None:
    copper = load_run("copper_text_v02")
    membrane = load_run("membrane_text_v02")
    copper_pdf = load_run("copper_pdf_v02")
    copper_verified = verified_record_evidence(copper)
    membrane_verified = verified_record_evidence(membrane)
    checks = {
        "same_cli_selected_two_plugins": (
            copper["selected_archetype"] == "material_substitution"
            and membrane["selected_archetype"]
            == "separation_membrane"
        ),
        "copper_model_output_compiled": (
            copper["passport"] is not None
            and copper["downstream"] is not None
            and len(copper["passport"]["foreground_cases"]) == 4
        ),
        "copper_record_evidence_complete": (
            copper_verified[0] == copper_verified[1] == 48
        ),
        "copper_performance_constraint_changes_decision": (
            copper["downstream"]["decision"][
                "lowest_gwp_unconstrained"
            ].endswith("_W30")
            and copper["downstream"]["decision"][
                "lowest_gwp_performance_qualified"
            ].endswith("_W10")
        ),
        "membrane_model_output_compiled": (
            membrane["passport"] is not None
            and membrane["downstream"] is not None
            and len(membrane["passport"]["foreground_cases"]) == 4
        ),
        "membrane_record_evidence_complete": (
            membrane_verified[0] == membrane_verified[1] == 40
        ),
        "membrane_conflicts_preserved": (
            {
                item["conflict_type"]
                for item in membrane["passport"]["conflicts"]
            }
            == {
                "feed_concentration",
                "sample_code",
                "chemical_frr",
            }
        ),
        "membrane_functional_unit_reverses_ranking": (
            membrane["downstream"]["decision"][
                "lowest_gwp_per_m2"
            ].startswith("GTCM-R1.24")
            and membrane["downstream"]["decision"][
                "lowest_gwp_per_m3_treated"
            ].startswith("GTCM-R3.63")
        ),
        "raw_pdf_is_accepted_but_abstains_when_figure_values_missing": (
            copper_pdf["document"]["media_type"]
            == "application/pdf"
            and copper_pdf["status"] == "abstained"
            and copper_pdf["abstention"]["reason_code"]
            == "missing_or_incompatible_inventory"
        ),
        "formal_runtime_has_no_gold_dependency": (
            formal_path_reads_gold() == []
        ),
    }
    summary = {
        "version": "v0.2",
        "validation_status": (
            "passed" if all(checks.values()) else "failed"
        ),
        "checks": checks,
        "formal_path_gold_references": formal_path_reads_gold(),
        "live_model": {
            "copper_text": {
                "model_id": copper["model_id"],
                "model_mode": copper["model_mode"],
                "record_evidence_verified": {
                    "verified": copper_verified[0],
                    "total": copper_verified[1],
                },
            },
            "membrane_text": {
                "model_id": membrane["model_id"],
                "model_mode": membrane["model_mode"],
                "record_evidence_verified": {
                    "verified": membrane_verified[0],
                    "total": membrane_verified[1],
                },
            },
        },
        "validated_scope": [
            "concrete binder substitution with mixture and performance data",
            "sintered ceramic separation membranes with formulation, flux, "
            "rejection, support mass and firing-energy data",
        ],
        "not_yet_validated": [
            "a third unseen heterogeneous solid-waste paper",
            "thermochemical recovery, hydrometallurgy, stabilization, soil "
            "reconstruction and multi-output processes",
            "scanned PDFs without OCR",
            "plots requiring image digitization inside the generic runtime",
            "full supply-chain LCI traversal from an openLCA database",
        ],
        "claim_boundary": (
            "The implementation is a two-archetype evidence-constrained "
            "agent, not an arbitrary-solid-waste-paper agent."
        ),
    }
    output = RUNS / "v02_validation_summary.json"
    output.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if summary["validation_status"] != "passed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
