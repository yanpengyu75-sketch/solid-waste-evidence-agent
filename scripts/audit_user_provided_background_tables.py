from __future__ import annotations

import json
from pathlib import Path

import openpyxl

from solid_waste_lci_agent.background_catalog import sha256


ROOT = Path(__file__).resolve().parents[1]
USER_DATA = ROOT / "data" / "background_databases" / "user_provided"


def workbook_shape(path: Path, sheet_name: str) -> dict[str, int]:
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    worksheet = workbook[sheet_name]
    result = {
        "rows": worksheet.max_row,
        "columns": worksheet.max_column,
        "sheet_count": len(workbook.sheetnames),
    }
    workbook.close()
    return result


def main() -> None:
    v39 = (
        USER_DATA
        / "ecoinvent_cumulative_lcia"
        / "Cut-off+Cumulative+LCIA+v3.9.xlsx"
    )
    v310 = (
        USER_DATA
        / "ecoinvent_cumulative_lcia"
        / "Cut-off Cumulative LCIA v3.10.xlsx"
    )
    cml_xls = USER_DATA / "lcia_methods" / "CML-IA_aug_2016.xls"
    cml_xlsx = (
        USER_DATA / "lcia_methods" / "CML-IA_aug_2016_converted.xlsx"
    )

    cml_workbook = openpyxl.load_workbook(
        cml_xlsx, read_only=True, data_only=True
    )
    cml_sheets = cml_workbook.sheetnames
    cml_workbook.close()

    audit = {
        "handling_note": (
            "These are user-provided licensed/reference files. Keep them "
            "local and do not redistribute them with a public code release."
        ),
        "files": [
            {
                "name": "ecoinvent 3.9.1 cut-off cumulative LCIA",
                "path": str(v39),
                "size_bytes": v39.stat().st_size,
                "sha256": sha256(v39),
                **workbook_shape(v39, "LCIA"),
                "classification": "cumulative_lcia_results_export",
                "is_complete_lci_database": False,
                "usable_for": [
                    "background emission-factor lookup",
                    "ecoinvent-version sensitivity",
                ],
                "not_usable_for": [
                    "reconstructing linked product systems",
                    "traversing technosphere supply chains",
                ],
            },
            {
                "name": "ecoinvent 3.10 cut-off cumulative LCIA",
                "path": str(v310),
                "size_bytes": v310.stat().st_size,
                "sha256": sha256(v310),
                **workbook_shape(v310, "LCIA"),
                "classification": "cumulative_lcia_results_export",
                "is_complete_lci_database": False,
                "usable_for": [
                    "primary background emission-factor lookup",
                    "ecoinvent-version sensitivity",
                ],
                "not_usable_for": [
                    "reconstructing linked product systems",
                    "traversing technosphere supply chains",
                ],
            },
            {
                "name": "CML-IA August 2016",
                "path": str(cml_xls),
                "converted_path": str(cml_xlsx),
                "size_bytes": cml_xls.stat().st_size,
                "sha256": sha256(cml_xls),
                "converted_sha256": sha256(cml_xlsx),
                "sheet_count": len(cml_sheets),
                "sheet_names": cml_sheets,
                "classification": (
                    "lcia_characterization_and_normalization_reference"
                ),
                "is_complete_lci_database": False,
                "usable_for": [
                    "CML characterization-factor reference",
                    "normalization and method sensitivity",
                ],
                "not_usable_for": [
                    "background process inventory lookup",
                    "technosphere product-system calculation",
                ],
            },
        ],
        "factor_extraction": json.loads(
            (
                ROOT / "results" / "ecoinvent_factor_extraction_audit.json"
            ).read_text(encoding="utf-8")
        ),
    }
    output = ROOT / "results" / "user_provided_database_audit.json"
    output.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
