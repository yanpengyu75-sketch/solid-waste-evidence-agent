from __future__ import annotations

import csv
import json
from pathlib import Path

from build_ecoinvent_factor_registry import SELECTORS, WORKBOOKS
from solid_waste_lci_agent.ecoinvent_excel import (
    find_cumulative_impact_matrix,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "factors"

CML_INDICATORS = [
    {
        "impact_key": "gwp100",
        "method": "CML v4.8 2016 no LT",
        "category": "climate change no LT",
        "indicator": "global warming potential (GWP100) no LT",
        "numerator_unit": "kg CO2e",
    },
    {
        "impact_key": "adp_fossil",
        "method": "CML v4.8 2016 no LT",
        "category": "energy resources: non-renewable no LT",
        "indicator": (
            "abiotic depletion potential (ADP): fossil fuels no LT"
        ),
        "numerator_unit": "MJ",
    },
    {
        "impact_key": "htp_inf",
        "method": "CML v4.8 2016 no LT",
        "category": "human toxicity no LT",
        "indicator": "human toxicity (HTP inf) no LT",
        "numerator_unit": "kg 1,4-DCB eq",
    },
    {
        "impact_key": "adp_elements",
        "method": "CML v4.8 2016 no LT",
        "category": "material resources: metals/minerals no LT",
        "indicator": (
            "abiotic depletion potential (ADP): elements "
            "(ultimate reserves) no LT"
        ),
        "numerator_unit": "kg Sb eq",
    },
]


def denominator_unit(unit: str) -> str:
    if unit == "metric ton*km":
        return "tkm"
    return unit


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    audit = {}
    for source_id, workbook_path in WORKBOOKS.items():
        records = find_cumulative_impact_matrix(
            workbook_path, SELECTORS, CML_INDICATORS
        )
        rows = []
        for selector in SELECTORS:
            for impact in CML_INDICATORS:
                lookup_key = (
                    selector["factor_key"],
                    impact["impact_key"],
                )
                record = records.get(lookup_key)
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
            OUTPUT / f"{source_id}_cml_v4_8_factor_registry.csv"
        )
        with output_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(
                stream, fieldnames=list(rows[0].keys())
            )
            writer.writeheader()
            writer.writerows(rows)
        expected = len(SELECTORS) * len(CML_INDICATORS)
        audit[source_id] = {
            "workbook": str(workbook_path),
            "found": len(records),
            "requested": expected,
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
    result_path = ROOT / "results" / "ecoinvent_cml_factor_audit.json"
    result_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
