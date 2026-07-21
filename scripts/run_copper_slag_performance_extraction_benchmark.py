from __future__ import annotations

import json
import pathlib
import subprocess
import tempfile


ROOT = pathlib.Path(__file__).resolve().parents[1]
CASE_DIR = (
    ROOT
    / "data/raw/public_cases/copper_slag_performance_2023"
)
CODEX = pathlib.Path(
    "/Applications/ChatGPT.app/Contents/Resources/codex"
)

FIELDS = [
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


def main() -> None:
    text = (CASE_DIR / "case_text.txt").read_text()
    gold = json.loads((CASE_DIR / "gold.json").read_text())
    case_properties = {
        field: {"type": "number"} for field in FIELDS
    }
    schema = {
        "type": "object",
        "properties": {
            "replacement_basis": {
                "type": "string",
                "enum": ["mass", "volume"],
            },
            "process_requirements": {
                "type": "object",
                "properties": {
                    "crushing": {"type": "boolean"},
                    "milling": {"type": "boolean"},
                },
                "required": ["crushing", "milling"],
                "additionalProperties": False,
            },
            "cases": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": case_properties,
                    "required": FIELDS,
                    "additionalProperties": False,
                },
            },
        },
        "required": [
            "replacement_basis",
            "process_requirements",
            "cases",
        ],
        "additionalProperties": False,
    }
    prompt = (
        "Extract the complete copper-slag concrete case. Preserve numeric "
        "values exactly. Distinguish whether replacement is on a mass or "
        "volume basis. Do not convert the basis. Derived figure values are "
        "already supplied as source-grounded digitized observations. Return "
        "only JSON matching the schema.\n\nSOURCE:\n"
        + text
    )
    with tempfile.TemporaryDirectory(
        prefix="copper_performance_benchmark_"
    ) as temp_dir:
        temp = pathlib.Path(temp_dir)
        schema_path = temp / "schema.json"
        output_path = temp / "output.json"
        schema_path.write_text(json.dumps(schema))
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
        prediction = json.loads(output_path.read_text())

    predicted_cases = prediction.get("cases", [])
    exact = 0
    total = len(gold) * len(FIELDS)
    field_mismatches = []
    for index, gold_case in enumerate(gold):
        predicted = (
            predicted_cases[index]
            if index < len(predicted_cases)
            else {}
        )
        for field in FIELDS:
            if predicted.get(field) == gold_case[field]:
                exact += 1
            else:
                field_mismatches.append(
                    {
                        "row": index,
                        "field": field,
                        "gold": gold_case[field],
                        "predicted": predicted.get(field),
                    }
                )
    report = {
        "source": "Silva et al. 2023 Tables 3 and 4 plus digitized Figure 5",
        "gold_rows": len(gold),
        "predicted_rows": len(predicted_cases),
        "replacement_basis_exact": (
            prediction.get("replacement_basis") == "volume"
        ),
        "process_requirements_exact": (
            prediction.get("process_requirements")
            == {"crushing": True, "milling": True}
        ),
        "numeric_field_exact_match": exact / total,
        "numeric_field_exact": exact,
        "numeric_field_total": total,
        "field_mismatches": field_mismatches,
    }
    (
        ROOT
        / "results/copper_slag_performance_extraction_benchmark.json"
    ).write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (
        ROOT
        / "results/copper_slag_performance_extraction_prediction.json"
    ).write_text(
        json.dumps(prediction, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
