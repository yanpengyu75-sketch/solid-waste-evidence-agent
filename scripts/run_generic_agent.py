from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.generic_agent import run_generic_agent
from solid_waste_lci_agent.llm_client import LLMClient


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the evidence-constrained solid-waste paper agent through "
            "one generic PDF/text entry point."
        )
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--model", default=None)
    parser.add_argument(
        "--reasoning-effort",
        choices=["minimal", "low", "medium", "high", "xhigh"],
        default=None,
    )
    parser.add_argument(
        "--model-timeout",
        type=int,
        default=360,
        help="Maximum seconds for each structured model call.",
    )
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument(
        "--max-source-chars",
        type=int,
        default=120_000,
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = run_generic_agent(
        args.input,
        args.output_dir,
        client=LLMClient(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout=args.model_timeout,
        ),
        max_retries=args.max_retries,
        max_source_chars=args.max_source_chars,
    )
    print(
        json.dumps(
            {
                "run_id": result.run_id,
                "status": result.status,
                "archetype": result.selected_archetype,
                "passport": str(args.output_dir / "passport.json")
                if result.passport
                else None,
                "downstream": str(args.output_dir / "downstream.json")
                if result.downstream
                else None,
                "run_result": str(args.output_dir / "run_result.json"),
                "abstention": (
                    result.abstention.model_dump(mode="json")
                    if result.abstention
                    else None
                ),
                "review_items": result.review_items,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if result.status in {"completed", "needs_review"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
