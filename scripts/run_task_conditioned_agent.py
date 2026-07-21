from __future__ import annotations

import argparse
import json

from solid_waste_lci_agent.llm_client import LLMClient
from solid_waste_lci_agent.task_agent import run_task_conditioned_agent


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Run the task-conditioned literature-to-model Agent on one paper."
        )
    )
    parser.add_argument("--input", required=True)
    parser.add_argument("--task", required=True)
    parser.add_argument("--output-dir", required=True)
    parser.add_argument(
        "--development-corpus",
        action="append",
        default=[],
        help="Development PDF/text file or directory; may be repeated",
    )
    parser.add_argument(
        "--compiled-task",
        default=None,
        help=(
            "Previously compiled and hash-frozen task JSON. When supplied, "
            "the evaluation paper cannot change the task schema."
        ),
    )
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--max-source-chars", type=int, default=40_000)
    args = parser.parse_args()
    client = LLMClient(
        model=args.model,
        reasoning_effort=args.reasoning_effort,
        timeout=args.timeout,
    )
    result = run_task_conditioned_agent(
        args.input,
        args.task,
        args.output_dir,
        development_corpus_paths=args.development_corpus,
        compiled_task_path=args.compiled_task,
        client=client,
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
