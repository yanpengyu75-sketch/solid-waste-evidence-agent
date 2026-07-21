from __future__ import annotations

import argparse
import json

from solid_waste_lci_agent.claim_agent import run_claim_readiness_agent
from solid_waste_lci_agent.llm_client import LLMClient


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Extract process-independent quantitative claims from one paper "
            "and apply deterministic evidence-readiness gates."
        )
    )
    parser.add_argument("--input", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--model", default="gpt-5.6-terra")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument("--max-retries", type=int, default=1)
    parser.add_argument("--max-source-chars", type=int, default=50_000)
    parser.add_argument("--question")
    parser.add_argument("--max-claims", type=int, default=5)
    args = parser.parse_args()

    result = run_claim_readiness_agent(
        args.input,
        args.output_dir,
        client=LLMClient(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout=args.timeout,
        ),
        max_retries=args.max_retries,
        max_source_chars=max(4_000, args.max_source_chars),
        scientific_question=args.question,
        max_claims=args.max_claims,
    )
    print(
        json.dumps(
            result.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
