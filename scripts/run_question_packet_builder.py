from __future__ import annotations

import argparse
import json

from solid_waste_lci_agent.llm_client import LLMClient
from solid_waste_lci_agent.question_packet import (
    run_question_packet_builder,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Construct one machine-provisional question and numeric anchor "
            "before the tested Agent is run."
        )
    )
    parser.add_argument("--input", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--model", default="gpt-5.6-terra")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument("--max-retries", type=int, default=1)
    parser.add_argument("--max-source-chars", type=int, default=60_000)
    args = parser.parse_args()
    result = run_question_packet_builder(
        args.input,
        args.output_dir,
        client=LLMClient(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout=args.timeout,
        ),
        max_retries=args.max_retries,
        max_source_chars=max(4_000, args.max_source_chars),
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
