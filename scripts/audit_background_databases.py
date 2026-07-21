from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

from solid_waste_lci_agent.background_catalog import (
    iter_jsonld_processes,
    sha256,
    write_process_index,
)


ROOT = Path(__file__).resolve().parents[1]
BACKGROUND = ROOT / "data" / "background_databases"

ARCHIVES = {
    "USLCI 1.2026-06.0 current JSON-LD": (
        BACKGROUND
        / "federal_lca_commons"
        / "uslci"
        / "USLCI_current_2026-07-13_JSON-LD.zip"
    ),
    "NIST CONMAT current JSON-LD": (
        BACKGROUND
        / "federal_lca_commons"
        / "nist_conmat"
        / "NIST_CONMAT_current_2026-07-13_JSON-LD.zip"
    ),
    "U.S. Electricity Baseline 1.2025-06.0 library": (
        BACKGROUND
        / "federal_lca_commons"
        / "uslci"
        / "U.S._electricity_baseline_v1.2025-06.0.zip"
    ),
}

REQUIRED = {
    "electricity_china": ["Electricity; at grid"],
    "electricity_us": ["Electricity; consumption mix", "Electricity; at grid"],
    "cement": ["Portland cement; production mix", "Portland cement; at plant"],
    "slag_cement": ["Slag cement; at plant"],
    "coarse_aggregate": ["Coarse aggregate from crushed stone", "Aggregates;"],
    "fine_aggregate": ["Construction sand and gravel", "Aggregates;"],
    "freight_truck": ["Transport, combination truck; diesel powered"],
    "landfill": ["Landfilling;", "landfill"],
    "waste_treatment": ["Wastewater treatment", "waste treatment"],
    "fly_ash": ["fly ash"],
    "steel_slag": ["steel slag"],
    "copper_slag": ["copper slag"],
    "sodium_hydroxide": ["sodium hydroxide", "caustic soda"],
    "sodium_silicate": ["sodium silicate"],
}


def main() -> None:
    all_records = []
    archive_rows = []
    for database_name, path in ARCHIVES.items():
        relative_path = path.relative_to(ROOT).as_posix()
        records = [
            replace(record, archive_path=relative_path)
            for record in iter_jsonld_processes(path, database_name)
        ]
        all_records.extend(records)
        archive_rows.append(
            {
                "database_name": database_name,
                "local_path": relative_path,
                "size_bytes": path.stat().st_size,
                "sha256": sha256(path),
                "process_count": len(records),
            }
        )

    process_index = BACKGROUND / "background_process_index.csv"
    write_process_index(all_records, process_index)

    mapping_rows = []
    for target, terms in REQUIRED.items():
        hits = [
            record
            for record in all_records
            if any(term.casefold() in record.process_name.casefold() for term in terms)
        ]
        exact_china = [
            record
            for record in hits
            if target == "electricity_china" and record.location == "China"
        ]
        if exact_china:
            hits = exact_china
        exact_us_grid_mix = [
            record
            for record in hits
            if target == "electricity_us"
            and record.location.startswith("United States of America")
            and record.process_name
            == "Electricity; at grid; consumption mix - US - US"
        ]
        if exact_us_grid_mix:
            hits = exact_us_grid_mix
        elif target == "electricity_us":
            hits = [
                record
                for record in hits
                if record.location.startswith("United States of America")
            ]
        status = "direct" if hits else "missing"
        for record in hits[:20] or [None]:
            mapping_rows.append(
                {
                    "target_flow": target,
                    "coverage_status": status,
                    "database_name": record.database_name if record else "",
                    "process_id": record.process_id if record else "",
                    "process_name": record.process_name if record else "",
                    "location": record.location if record else "",
                    "notes": (
                        "候选过程已找到；排放因子仍需在 openLCA 中完成链接和 LCIA 计算。"
                        if record
                        else "当前公开包中未找到，需文献因子、代理过程或其他数据库。"
                    ),
                }
            )

    with (BACKGROUND / "background_mapping.csv").open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(mapping_rows[0].keys()),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(mapping_rows)

    summary = {
        "archives": archive_rows,
        "process_index": process_index.relative_to(ROOT).as_posix(),
        "indexed_processes": len(all_records),
        "coverage": {
            target: any(
                row["target_flow"] == target and row["coverage_status"] == "direct"
                for row in mapping_rows
            )
            for target in REQUIRED
        },
    }
    output = ROOT / "results" / "background_database_audit.json"
    output.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
