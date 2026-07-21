from __future__ import annotations

import csv
import json
from pathlib import Path

from build_ecoinvent_cml_factor_registry import CML_INDICATORS
from build_ecoinvent_factor_registry import WORKBOOKS
from solid_waste_lci_agent.ecoinvent_excel import (
    find_cumulative_impact_matrix,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "factors"

SELECTORS = [
    {
        "factor_key": "electricity_cn_medium_voltage",
        "activity_name": "market group for electricity, medium voltage",
        "geography": "CN",
        "reference_product": "electricity, medium voltage",
        "status": "published",
        "notes": "China medium-voltage electricity used for firing and processing scenarios.",
    },
    {
        "factor_key": "bauxite_market",
        "activity_name": "market for bauxite",
        "geography": "GLO",
        "reference_product": "bauxite",
        "status": "published",
        "notes": "Global bauxite market used for the support mineral.",
    },
    {
        "factor_key": "aluminium_oxide_non_metallurgical",
        "activity_name": "market for aluminium oxide, non-metallurgical",
        "geography": "RoW",
        "reference_product": "aluminium oxide, non-metallurgical",
        "status": "published",
        "notes": "Proxy for the high-purity alumina separation layer.",
    },
    {
        "factor_key": "maize_starch_market",
        "activity_name": "market for maize starch",
        "geography": "GLO",
        "reference_product": "maize starch",
        "status": "published",
        "notes": "Proxy for the 5 phr starch pore former.",
    },
]


def denominator_unit(unit: str) -> str:
    return "tkm" if unit == "metric ton*km" else unit


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    audit: dict[str, object] = {}
    for source_id, workbook_path in WORKBOOKS.items():
        records = find_cumulative_impact_matrix(
            workbook_path, SELECTORS, CML_INDICATORS
        )
        rows: list[dict[str, object]] = []
        for selector in SELECTORS:
            for impact in CML_INDICATORS:
                key = (selector["factor_key"], impact["impact_key"])
                record = records.get(key)
                if record is None:
                    continue
                rows.append(
                    {
                        "factor_key": selector["factor_key"],
                        "impact_key": impact["impact_key"],
                        "value": record.impact_value,
                        "unit": (
                            f"{impact['numerator_unit']}/"
                            f"{denominator_unit(record.unit)}"
                        ),
                        "geography": record.geography,
                        "source_type": "ecoinvent_cumulative_lcia_excel",
                        "source_id": source_id,
                        "status": selector["status"],
                        "notes": selector["notes"],
                        "activity_name": record.activity_name,
                        "reference_product": record.reference_product,
                        "reference_amount": record.reference_amount,
                        "dataset_id": record.dataset_id,
                        "method": record.method,
                        "category": record.category,
                        "indicator": record.indicator,
                        "source_file": str(workbook_path),
                    }
                )
        output_path = (
            OUTPUT / f"{source_id}_graphite_membrane_cml_factor_registry.csv"
        )
        with output_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=list(rows[0].keys())
            )
            writer.writeheader()
            writer.writerows(rows)

        requested = len(SELECTORS) * len(CML_INDICATORS)
        audit[source_id] = {
            "workbook": str(workbook_path),
            "found": len(records),
            "requested": requested,
            "missing": [
                {
                    "factor_key": selector["factor_key"],
                    "impact_key": impact["impact_key"],
                }
                for selector in SELECTORS
                for impact in CML_INDICATORS
                if (
                    selector["factor_key"],
                    impact["impact_key"],
                )
                not in records
            ],
            "output": str(output_path),
        }

    result = ROOT / "results" / "graphite_membrane_factor_audit.json"
    result.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
