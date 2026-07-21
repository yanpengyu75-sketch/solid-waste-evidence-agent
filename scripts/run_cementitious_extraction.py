from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.cementitious_adapter import (
    METHODS,
    run_cementitious_extraction,
)
from solid_waste_lci_agent.llm_client import LLMClient


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Extract mixture-level cementitious data and exact 28-day "
            "compressive strength from one PDF or text file."
        )
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument(
        "--method",
        choices=sorted(METHODS),
        default="full_agent",
    )
    parser.add_argument("--model", default=None)
    parser.add_argument(
        "--reasoning-effort",
        choices=["minimal", "low", "medium", "high", "xhigh"],
        default=None,
    )
    parser.add_argument("--model-timeout", type=int, default=360)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--max-source-chars", type=int, default=160_000)
    parser.add_argument(
        "--paper-id",
        default=None,
        help="Stable DOI or corpus identifier written into dataset rows.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = run_cementitious_extraction(
        args.input,
        args.output_dir,
        method=args.method,
        client=LLMClient(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout=args.model_timeout,
        ),
        max_retries=args.max_retries,
        max_source_chars=args.max_source_chars,
        paper_id=args.paper_id,
    )
    print(json.dumps(result.model_dump(mode="json"), ensure_ascii=False, indent=2))
    return 0 if result.status in {"completed", "needs_review"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
