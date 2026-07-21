from __future__ import annotations

import csv
import json
from pathlib import Path

from solid_waste_lci_agent.background_resolver import (
    BackgroundFactorResolver,
    BackgroundQuery,
)


ROOT = Path(__file__).resolve().parents[1]
INDEX = (
    ROOT
    / "data/background_databases/derived"
    / "ecoinvent_3_10_cumulative_lcia_index.sqlite"
)
REGISTRY = (
    ROOT
    / "data/factors"
    / "ecoinvent_3_10_cutoff_cml_v4_8_factor_registry.csv"
)
OUTPUT = ROOT / "results/ecoinvent_resolver_regression_audit.json"


def denominator_unit(row: dict[str, str]) -> str:
    return (
        "tkm"
        if row["factor_key"] == "transport_kgco2e_per_tkm"
        else "kWh"
        if "per_kwh" in row["factor_key"]
        else "kg"
    )


def role_for(row: dict[str, str]) -> str:
    if row["activity_name"].casefold().startswith("treatment of"):
        return "treatment"
    if float(row["reference_amount"]) < 0:
        return "waste"
    return "product"


def main() -> None:
    rows = list(csv.DictReader(REGISTRY.open(encoding="utf-8")))
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row["factor_key"], []).append(row)
    resolver = BackgroundFactorResolver(INDEX)
    cases: list[dict[str, object]] = []
    failed: list[str] = []
    for factor_key, factor_rows in grouped.items():
        first = factor_rows[0]
        query = BackgroundQuery(
            name=first["reference_product"],
            unit=denominator_unit(first),
            geographies=(first["geography"],),
            role=role_for(first),
            activity_name_hint=first["activity_name"],
            reference_product_hint=first["reference_product"],
        )
        resolution = resolver.resolve(query)
        selected = resolution.selected
        expected_impacts = {
            row["impact_key"]: float(row["value"])
            for row in factor_rows
        }
        values_match = bool(
            selected
            and all(
                abs(
                    selected.impacts[impact_key]
                    - expected_value
                )
                <= 1e-12
                for impact_key, expected_value
                in expected_impacts.items()
            )
        )
        passed = bool(
            resolution.status == "auto_selected"
            and selected
            and selected.dataset_id == first["dataset_id"]
            and selected.activity_name == first["activity_name"]
            and selected.reference_product
            == first["reference_product"]
            and selected.geography == first["geography"]
            and values_match
        )
        if not passed:
            failed.append(factor_key)
        cases.append(
            {
                "factor_key": factor_key,
                "passed": passed,
                "status": resolution.status,
                "expected_dataset_id": first["dataset_id"],
                "selected_dataset_id": (
                    selected.dataset_id if selected else None
                ),
                "expected_geography": first["geography"],
                "selected_geography": (
                    selected.geography if selected else None
                ),
                "values_match": values_match,
                "top_score": (
                    selected.score
                    if selected
                    else resolution.candidates[0].score
                    if resolution.candidates
                    else None
                ),
            }
        )
    audit = {
        "index": str(INDEX),
        "registry": str(REGISTRY),
        "factor_count": len(grouped),
        "passed_count": len(grouped) - len(failed),
        "failed_factor_keys": failed,
        "all_passed": not failed,
        "cases": cases,
    }
    OUTPUT.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    raise SystemExit(0 if not failed else 1)


if __name__ == "__main__":
    main()
