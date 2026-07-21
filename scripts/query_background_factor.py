from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.background_resolver import (
    BackgroundFactorResolver,
    BackgroundQuery,
)


ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("name")
    parser.add_argument("--unit", default=None)
    parser.add_argument("--geography", action="append")
    parser.add_argument(
        "--role",
        choices=["product", "waste", "treatment"],
        default="product",
    )
    parser.add_argument(
        "--index",
        type=Path,
        default=ROOT / "data/background_databases/derived/"
        "ecoinvent_3_10_cumulative_lcia_index.sqlite",
    )
    args = parser.parse_args()
    query = BackgroundQuery(
        name=args.name,
        unit=args.unit,
        geographies=tuple(
            args.geography or ["CN", "RoW", "GLO"]
        ),
        role=args.role,
    )
    result = BackgroundFactorResolver(args.index).resolve(query)
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    raise SystemExit(0 if result.status == "auto_selected" else 2)


if __name__ == "__main__":
    main()
