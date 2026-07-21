from __future__ import annotations

import csv
import json
from pathlib import Path

from solid_waste_lci_agent.ecoinvent_excel import find_cumulative_impacts


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "background_databases" / "user_provided"
OUTPUT = ROOT / "data" / "factors"

WORKBOOKS = {
    "ecoinvent_3_9_1_cutoff": (
        DATA
        / "ecoinvent_cumulative_lcia"
        / "Cut-off+Cumulative+LCIA+v3.9.xlsx"
    ),
    "ecoinvent_3_10_cutoff": (
        DATA
        / "ecoinvent_cumulative_lcia"
        / "Cut-off Cumulative LCIA v3.10.xlsx"
    ),
}

SELECTORS = [
    {
        "factor_key": "electricity_kgco2e_per_kwh",
        "activity_name": "market group for electricity, medium voltage",
        "geography": "CN",
        "reference_product": "electricity, medium voltage",
        "status": "published",
        "notes": "中国中压电力市场组。",
    },
    {
        "factor_key": "transport_kgco2e_per_tkm",
        "activity_name": "market for transport, freight, lorry, unspecified",
        "geography": "RoW",
        "reference_product": "transport, freight, lorry, unspecified",
        "status": "published",
        "notes": "RoW 未指定货车市场；用于无车辆等级信息的筛查情景。",
    },
    {
        "factor_key": "sodium_hydroxide_kgco2e_per_kg",
        "activity_name": "market for sodium hydroxide, without water, in 50% solution state",
        "geographies": ["RoW", "GLO"],
        "reference_product": "sodium hydroxide, without water, in 50% solution state",
        "status": "published",
        "notes": "按无水 NaOH 质量计，但供应形态为 50% 溶液；优先 RoW，旧版本缺失时使用 GLO。",
    },
    {
        "factor_key": "sodium_silicate_kgco2e_per_kg",
        "activity_name": "market for sodium silicate, without water, in 37% solution state",
        "geography": "RoW",
        "reference_product": "sodium silicate, without water, in 37% solution state",
        "status": "published",
        "notes": "按无水硅酸钠质量计，但供应形态为 37% 溶液。",
    },
    {
        "factor_key": "coarse_aggregate_kgco2e_per_kg",
        "activity_name": "market for gravel, crushed",
        "geography": "RoW",
        "reference_product": "gravel, crushed",
        "status": "published",
        "notes": "粗骨料代理。",
    },
    {
        "factor_key": "fine_aggregate_kgco2e_per_kg",
        "activity_name": "market for sand",
        "geography": "RoW",
        "reference_product": "sand",
        "status": "published",
        "notes": "细骨料代理。",
    },
    {
        "factor_key": "water_kgco2e_per_kg",
        "activity_name": "market for tap water",
        "geographies": ["RoW", "GLO"],
        "reference_product": "tap water",
        "status": "published",
        "notes": "混凝土拌合水的 tap-water 筛查代理；优先 RoW。",
    },
    {
        "factor_key": "superplasticizer_kgco2e_per_kg",
        "activity_name": "market for plasticiser, for concrete, based on sulfonated melamine formaldehyde",
        "geography": "GLO",
        "reference_product": "plasticiser, for concrete, based on sulfonated melamine formaldehyde",
        "status": "published",
        "notes": "UCI 数据中 superplasticizer 的筛查代理，实际产品类型未知。",
    },
    {
        "factor_key": "portland_cement_kgco2e_per_kg",
        "activity_name": "market for cement, Portland",
        "geography": "RoW",
        "reference_product": "cement, Portland",
        "status": "published",
        "notes": "RoW 波特兰水泥市场。",
    },
    {
        "factor_key": "ggbfs_kgco2e_per_kg",
        "activity_name": "market for ground granulated blast furnace slag",
        "geography": "RoW",
        "reference_product": "ground granulated blast furnace slag",
        "status": "published",
        "notes": "包含磨细和市场供应；不得与零负担钢渣情景混用。",
    },
    {
        "factor_key": "blast_furnace_slag_kgco2e_per_kg",
        "activity_name": "market for blast furnace slag",
        "geographies": ["RoW", "GLO"],
        "reference_product": "blast furnace slag",
        "status": "published",
        "notes": "未磨细高炉渣市场；优先 RoW，旧版本缺失时使用 GLO。",
    },
    {
        "factor_key": "basic_oxygen_furnace_slag_recovery_kgco2e_per_kg",
        "activity_name": "market for basic oxygen furnace slag, for recovery",
        "geography": "RoW",
        "reference_product": "basic oxygen furnace slag, for recovery",
        "status": "scenario_only",
        "notes": "cut-off 回收情景为零；后续破碎、磨细、运输必须另计。",
    },
    {
        "factor_key": "copper_slag_market_kgco2e_per_kg",
        "activity_name": "market for copper slag",
        "geography": "GLO",
        "reference_product": "copper slag",
        "status": "scenario_only",
        "notes": "参考产品量为 -1 kg，表示废物流/处理服务；不能直接当作普通正产品因子。",
    },
    {
        "factor_key": "copper_cathode_kgco2e_per_kg",
        "activity_name": "market for copper, cathode",
        "geography": "GLO",
        "reference_product": "copper, cathode",
        "status": "scenario_only",
        "notes": "仅用于重建文献中的铜生产经济分配情景；不能视为铜渣的默认 cut-off 因子。",
    },
    {
        "factor_key": "waste_concrete_recycling_kgco2e_per_kg",
        "activity_name": "treatment of waste concrete, not reinforced, recycling",
        "geography": "RoW",
        "reference_product": "waste concrete, not reinforced",
        "status": "scenario_only",
        "notes": "参考产品量为 -1 kg 的废物处理过程。",
    },
    {
        "factor_key": "waste_concrete_landfill_kgco2e_per_kg",
        "activity_name": "treatment of waste concrete, inert material landfill",
        "geography": "RoW",
        "reference_product": "waste concrete",
        "status": "scenario_only",
        "notes": "参考产品量为 -1 kg 的废物处理过程。",
    },
]


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    audit = {}
    for source_id, workbook_path in WORKBOOKS.items():
        records = find_cumulative_impacts(workbook_path, SELECTORS)
        output_path = OUTPUT / f"{source_id}_ipcc2021_factor_registry.csv"
        rows = []
        for selector in SELECTORS:
            key = selector["factor_key"]
            record = records.get(key)
            if record is None:
                continue
            rows.append(
                {
                    "factor_key": key,
                    "value": record.impact_value,
                    "unit": (
                        "kg CO2e/tkm"
                        if record.unit == "metric ton*km"
                        else f"kg CO2e/{record.unit}"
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
        with output_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        audit[source_id] = {
            "workbook": str(workbook_path),
            "found": len(records),
            "requested": len(SELECTORS),
            "missing": [
                selector["factor_key"]
                for selector in SELECTORS
                if selector["factor_key"] not in records
            ],
            "output": str(output_path),
        }
    result_path = ROOT / "results" / "ecoinvent_factor_extraction_audit.json"
    result_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
