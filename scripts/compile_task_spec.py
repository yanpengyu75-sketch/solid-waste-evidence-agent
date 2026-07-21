from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

from solid_waste_lci_agent.ingest import ingest_document
from solid_waste_lci_agent.llm_client import LLMClient
from solid_waste_lci_agent.task_compiler import (
    compile_task_spec,
    induce_corpus_field_proposals,
    load_task_spec,
)


def read_corpus(paths: list[str]) -> list[str]:
    texts: list[str] = []
    for raw_path in paths:
        path = Path(raw_path)
        if path.is_dir():
            candidates = sorted(
                item
                for item in path.rglob("*")
                if item.is_file()
                and item.suffix.casefold()
                in {".pdf", ".txt", ".md", ".text"}
            )
        else:
            candidates = [path]
        for candidate in candidates:
            texts.append(ingest_document(candidate).source_text)
    return texts


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Compile a scientific task description into a minimum, "
            "evidence-linked literature extraction schema."
        )
    )
    parser.add_argument("--task", required=True, help="Task-spec JSON file")
    parser.add_argument(
        "--corpus",
        action="append",
        default=[],
        help="Development text file or directory; may be repeated",
    )
    parser.add_argument(
        "--output",
        required=True,
        help="Output compiled-task JSON file",
    )
    parser.add_argument(
        "--induce-fields-with-model",
        action="store_true",
        help=(
            "Ask the model to propose repeated corpus fields; every proposal "
            "is quote-verified in at least two development documents."
        ),
    )
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--timeout", type=int, default=360)
    parser.add_argument(
        "--induction-chars-per-document",
        type=int,
        default=12_000,
    )
    parser.add_argument(
        "--claim-cache-dir",
        default=None,
        help=(
            "Directory for hash-checked per-document model responses. "
            "Successful documents are reused after provider failures."
        ),
    )
    parser.add_argument(
        "--induction-document-attempts",
        type=int,
        default=2,
    )
    args = parser.parse_args()

    spec = load_task_spec(args.task)
    corpus_texts = read_corpus(args.corpus)
    proposals = None
    if args.induce_fields_with_model:
        client = LLMClient(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout=args.timeout,
        )
        try:
            output = Path(args.output)
            claim_cache_dir = (
                Path(args.claim_cache_dir)
                if args.claim_cache_dir
                else output.with_name(f"{output.stem}.claims")
            )
            proposals = induce_corpus_field_proposals(
                spec,
                corpus_texts,
                client=client,
                max_chars_per_document=max(
                    4_000,
                    args.induction_chars_per_document,
                ),
                claim_cache_dir=claim_cache_dir,
                max_document_attempts=max(
                    1,
                    args.induction_document_attempts,
                ),
            )
        except Exception as exc:
            failure_path = output.with_name(
                f"{output.stem}.failure.json"
            )
            failure_path.parent.mkdir(parents=True, exist_ok=True)
            failure = {
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "task_id": spec.task_id,
                "status": "schema_induction_failed",
                "compiled_task_written": False,
                "model": args.model,
                "reasoning_effort": args.reasoning_effort,
                "development_document_count": len(corpus_texts),
                "error_type": type(exc).__name__,
                "error": str(exc),
            }
            failure_path.write_text(
                json.dumps(failure, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            print(
                json.dumps(failure, ensure_ascii=False, indent=2)
            )
            raise SystemExit(2) from exc
    compiled = compile_task_spec(
        spec,
        corpus_texts=corpus_texts,
        corpus_field_proposals=proposals,
    )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(
            compiled.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    induction_metadata_path = None
    if args.induce_fields_with_model:
        induction_metadata_path = output.with_name(
            f"{output.stem}.induction.json"
        )
        induction_metadata_path.write_text(
            json.dumps(
                {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "task_id": compiled.task_id,
                    "status": "schema_induction_completed",
                    "model": args.model,
                    "reasoning_effort": args.reasoning_effort,
                    "development_document_count": len(corpus_texts),
                    "max_chars_per_document": max(
                        4_000,
                        args.induction_chars_per_document,
                    ),
                    "claim_cache_dir": str(claim_cache_dir),
                    "schema_hash": compiled.schema_hash,
                    "accepted_model_fields": compiled.corpus_signal[
                        "model_proposed_fields_accepted"
                    ],
                    "rejected_model_fields": compiled.corpus_signal[
                        "model_proposed_fields_rejected"
                    ],
                    "compiled_task_output": str(output),
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
    print(
        json.dumps(
            {
                "task_id": compiled.task_id,
                "status": compiled.status,
                "required_fields": len(compiled.required_fields),
                "optional_fields": len(compiled.optional_fields),
                "schema_hash": compiled.schema_hash,
                "output": str(output),
                "induction_metadata": (
                    str(induction_metadata_path)
                    if induction_metadata_path is not None
                    else None
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
