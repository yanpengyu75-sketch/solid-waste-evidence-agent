from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.background_resolver import build_ecoinvent_index


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--workbook",
        type=Path,
        default=ROOT / "data/background_databases/user_provided/"
        "ecoinvent_cumulative_lcia/Cut-off Cumulative LCIA v3.10.xlsx",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / "data/background_databases/derived/"
        "ecoinvent_3_10_cumulative_lcia_index.sqlite",
    )
    args = parser.parse_args()
    result = build_ecoinvent_index(args.workbook, args.output)
    audit = ROOT / "results/ecoinvent_3_10_search_index_audit.json"
    audit.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
