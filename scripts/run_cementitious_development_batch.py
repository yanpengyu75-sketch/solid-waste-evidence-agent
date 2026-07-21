from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

from solid_waste_lci_agent.cementitious_adapter import (
    METHODS,
    run_cementitious_extraction,
)
from solid_waste_lci_agent.cementitious_schema import CementitiousRunResult
from solid_waste_lci_agent.llm_client import LLMClient
from solid_waste_lci_agent.run_settings import (
    load_run_settings,
    settings_payload,
)


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = (
    ROOT
    / "data/corpus/discovery/cementitious_v1"
    / "cementitious_extraction_development_manifest.csv"
)
OUTPUT = ROOT / "results/cementitious_development"
DEFAULT_CONFIG = ROOT / "configs/cementitious_development_run_v1.json"


def _slug(value: str) -> str:
    return (
        value.replace("https://doi.org/", "")
        .replace("/", "_")
        .replace("(", "")
        .replace(")", "")
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the three frozen extraction methods over the registered "
            "cementitious adapter-development papers. Existing run results "
            "are resumed without another model call."
        )
    )
    parser.add_argument(
        "--methods",
        nargs="+",
        choices=sorted(METHODS),
        default=sorted(METHODS),
    )
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--model", default=None)
    parser.add_argument("--reasoning-effort", default=None)
    parser.add_argument("--model-timeout", type=int, default=None)
    parser.add_argument("--max-source-chars", type=int, default=None)
    parser.add_argument("--max-retries", type=int, default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    settings, config_sha256 = load_run_settings(args.config)
    override_values = {
        "model": args.model,
        "reasoning_effort": args.reasoning_effort,
        "model_timeout_seconds": args.model_timeout,
        "max_source_chars": args.max_source_chars,
        "max_retries": args.max_retries,
    }
    overrides = {
        key: value
        for key, value in override_values.items()
        if value is not None and value != getattr(settings, key)
    }
    resolved = settings.model_copy(update=overrides)
    runner_commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()
    papers = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    if args.limit > 0:
        papers = papers[: args.limit]
    client = LLMClient(
        model=resolved.model,
        reasoning_effort=resolved.reasoning_effort,
        timeout=resolved.model_timeout_seconds,
    )
    rows = []
    total = len(papers) * len(args.methods)
    index = 0
    for paper in papers:
        source = ROOT / paper["source_path"]
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if digest != paper["sha256"]:
            raise ValueError(f"source hash changed: {paper['paper_id']}")
        if paper["role"] != "cementitious_extraction_development":
            raise ValueError(f"invalid development role: {paper['paper_id']}")
        for method in args.methods:
            index += 1
            output = OUTPUT / _slug(paper["paper_id"]) / method
            result_path = output / "run_result.json"
            if result_path.exists():
                result = CementitiousRunResult.model_validate_json(
                    result_path.read_text(encoding="utf-8")
                )
                resumed = True
            else:
                result = run_cementitious_extraction(
                    source,
                    output,
                    method=method,
                    client=client,
                    max_retries=resolved.max_retries,
                    max_source_chars=resolved.max_source_chars,
                    paper_id=paper["paper_id"],
                )
                resumed = False
            rows.append(
                {
                    "paper_id": paper["paper_id"],
                    "method": method,
                    "status": result.status,
                    "extracted_record_count": (
                        result.extracted_record_count
                    ),
                    "compiled_row_count": result.compiled_row_count,
                    "model_ready_row_count": result.model_ready_row_count,
                    "model_mode": result.model_mode,
                    "model_id": result.model_id,
                    "reasoning_effort": (
                        "unknown_historical"
                        if resumed
                        else resolved.reasoning_effort
                    ),
                    "model_timeout_seconds": (
                        ""
                        if resumed
                        else resolved.model_timeout_seconds
                    ),
                    "max_source_chars": (
                        ""
                        if resumed
                        else resolved.max_source_chars
                    ),
                    "max_retries": (
                        "" if resumed else resolved.max_retries
                    ),
                    "runner_commit": (
                        "historical_run" if resumed else runner_commit
                    ),
                    "run_config_sha256": (
                        "" if resumed else config_sha256
                    ),
                    "resumed_existing_run": resumed,
                    "run_result_path": str(result_path.relative_to(ROOT)),
                    "formal_validation": False,
                }
            )
            print(
                f"[{index}/{total}] {paper['paper_id']} / {method}: "
                f"{result.status}, model-ready="
                f"{result.model_ready_row_count}",
                flush=True,
            )
    aggregate_rows = []
    for paper in papers:
        for method in sorted(METHODS):
            result_path = (
                OUTPUT / _slug(paper["paper_id"]) / method / "run_result.json"
            )
            if not result_path.exists():
                continue
            result = CementitiousRunResult.model_validate_json(
                result_path.read_text(encoding="utf-8")
            )
            aggregate_rows.append(
                {
                    "paper_id": paper["paper_id"],
                    "method": method,
                    "status": result.status,
                    "extracted_record_count": result.extracted_record_count,
                    "compiled_row_count": result.compiled_row_count,
                    "model_ready_row_count": result.model_ready_row_count,
                    "model_mode": result.model_mode,
                    "model_id": result.model_id,
                    "run_result_path": str(result_path.relative_to(ROOT)),
                    "formal_validation": False,
                }
            )
    expected_runs = len(papers) * len(METHODS)
    automatic_batch_complete = len(aggregate_rows) == expected_runs
    audit = {
        "status": (
            "development_batch_complete"
            if automatic_batch_complete
            else "development_batch_in_progress"
        ),
        "formal_validation": False,
        "papers": len({row["paper_id"] for row in aggregate_rows}),
        "runs": len(aggregate_rows),
        "expected_runs": expected_runs,
        "automatic_batch_complete": automatic_batch_complete,
        "methods": sorted({row["method"] for row in aggregate_rows}),
        "status_counts": dict(
            sorted(Counter(row["status"] for row in aggregate_rows).items())
        ),
        "method_status_counts": {
            method: dict(
                sorted(
                    Counter(
                        row["status"]
                        for row in aggregate_rows
                        if row["method"] == method
                    ).items()
                )
            )
            for method in sorted({row["method"] for row in aggregate_rows})
        },
        "total_model_ready_rows": sum(
            row["model_ready_row_count"] for row in aggregate_rows
        ),
        "runner_commit": runner_commit,
        "new_call_run_settings": settings_payload(
            resolved,
            config_path=str(args.config.relative_to(ROOT)),
            config_sha256=config_sha256,
        ),
        "settings_overrides": overrides,
        "resumed_historical_runs": sum(
            bool(row["resumed_existing_run"]) for row in rows
        ),
        "requested_runs_this_invocation": len(rows),
        "interpretation": (
            "These runs prepare and debug the downstream adapter. They "
            "cannot enter Gold, sealed evaluation, RQ1 or RQ3 evidence."
        ),
    }
    with (OUTPUT / "development_batch_manifest.csv").open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(aggregate_rows[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(aggregate_rows)
    (OUTPUT / "development_batch_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
