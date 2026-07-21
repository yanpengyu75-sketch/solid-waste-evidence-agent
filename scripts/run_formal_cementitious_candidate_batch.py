from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from solid_waste_lci_agent.cementitious_adapter import (
    METHODS,
    run_cementitious_extraction,
)
from solid_waste_lci_agent.cementitious_schema import CementitiousRunResult
from solid_waste_lci_agent.formal_cementitious import (
    assert_frozen_pipeline,
)
from solid_waste_lci_agent.llm_client import LLMClient
from solid_waste_lci_agent.run_settings import (
    load_run_settings,
    settings_payload,
)


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = (
    ROOT
    / "data/corpus/discovery/cementitious_v1"
    / "formal_cementitious_candidate_manifest.csv"
)
OUTPUT = ROOT / "results/cementitious_formal_candidates"
DEFAULT_CONFIG = ROOT / "configs/formal_cementitious_run_v1.json"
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
            "Run frozen cementitious candidates without allowing their "
            "outputs to modify the adapter or generic Agent."
        )
    )
    parser.add_argument(
        "--methods",
        nargs="+",
        choices=sorted(METHODS),
        default=["full_agent"],
    )
    parser.add_argument("--start-rank", type=int, default=1)
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    return parser.parse_args()


def _run_one(
    paper: dict[str, str],
    method: str,
    *,
    settings: Any,
) -> dict[str, Any]:
    source = ROOT / paper["source_path"]
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != paper["sha256"]:
        raise ValueError(f"source hash changed: {paper['paper_id']}")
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
            client=LLMClient(
                model=settings.model,
                reasoning_effort=settings.reasoning_effort,
                timeout=settings.model_timeout_seconds,
            ),
            max_retries=settings.max_retries,
            max_source_chars=settings.max_source_chars,
            paper_id=paper["paper_id"],
        )
        resumed = False
    return {
        "selection_rank": int(paper["selection_rank"]),
        "paper_id": paper["paper_id"],
        "method": method,
        "status": result.status,
        "extracted_record_count": result.extracted_record_count,
        "compiled_row_count": result.compiled_row_count,
        "model_ready_row_count": result.model_ready_row_count,
        "model_mode": result.model_mode,
        "model_id": result.model_id,
        "resumed_existing_run": resumed,
        "run_result_path": str(result_path.relative_to(ROOT)),
        "formal_candidate_only": True,
        "human_gold_status": paper["gold_status"],
    }


def _scan_existing(
    papers: list[dict[str, str]],
) -> list[dict[str, Any]]:
    rows = []
    for paper in papers:
        for method in sorted(METHODS):
            result_path = (
                OUTPUT
                / _slug(paper["paper_id"])
                / method
                / "run_result.json"
            )
            if not result_path.exists():
                continue
            result = CementitiousRunResult.model_validate_json(
                result_path.read_text(encoding="utf-8")
            )
            rows.append(
                {
                    "selection_rank": int(paper["selection_rank"]),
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
                    "run_result_path": str(result_path.relative_to(ROOT)),
                    "formal_candidate_only": True,
                    "human_gold_status": paper["gold_status"],
                }
            )
    return rows


def main() -> int:
    args = parse_args()
    if args.workers < 1 or args.workers > 8:
        raise ValueError("--workers must be between 1 and 8")
    settings, config_sha256 = load_run_settings(args.config)
    papers = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    if not papers:
        raise ValueError("formal candidate manifest is empty")
    frozen_commits = {row["frozen_code_commit"] for row in papers}
    if len(frozen_commits) != 1:
        raise ValueError("candidate manifest has multiple frozen commits")
    frozen_commit = next(iter(frozen_commits))
    assert_frozen_pipeline(root=ROOT, commit=frozen_commit)
    for paper in papers:
        if (
            paper["role"] != "formal_cementitious_candidate"
            or paper["used_for_tuning"] != "false"
            or paper["may_modify_adapter"] != "false"
            or paper["frozen_before_agent_run"] != "true"
        ):
            raise ValueError(
                f"invalid formal candidate role flags: {paper['paper_id']}"
            )
    selected = [
        paper
        for paper in papers
        if int(paper["selection_rank"]) >= args.start_rank
    ]
    if args.limit > 0:
        selected = selected[: args.limit]
    tasks = [
        (paper, method)
        for paper in selected
        for method in args.methods
    ]
    invocation_rows = []
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                _run_one,
                paper,
                method,
                settings=settings,
            ): (paper, method)
            for paper, method in tasks
        }
        for index, future in enumerate(as_completed(futures), start=1):
            paper, method = futures[future]
            row = future.result()
            invocation_rows.append(row)
            print(
                f"[{index}/{len(tasks)}] rank={paper['selection_rank']} "
                f"{paper['paper_id']} / {method}: {row['status']}, "
                f"model-ready={row['model_ready_row_count']}",
                flush=True,
            )
    aggregate_rows = _scan_existing(papers)
    aggregate_rows.sort(
        key=lambda row: (row["selection_rank"], row["method"])
    )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if aggregate_rows:
        with (OUTPUT / "formal_batch_manifest.csv").open(
            "w",
            newline="",
            encoding="utf-8",
        ) as stream:
            writer = csv.DictWriter(
                stream,
                fieldnames=list(aggregate_rows[0]),
                lineterminator="\n",
            )
            writer.writeheader()
            writer.writerows(aggregate_rows)
    audit = {
        "status": "formal_candidate_machine_extraction_in_progress",
        "formal_accuracy_validated": False,
        "downstream_utility_validated": False,
        "frozen_code_commit": frozen_commit,
        "runner_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
        ).strip(),
        "run_settings": settings_payload(
            settings,
            config_path=str(args.config.relative_to(ROOT)),
            config_sha256=config_sha256,
        ),
        "frozen_candidates": len(papers),
        "runs_available": len(aggregate_rows),
        "papers_with_any_run": len(
            {row["paper_id"] for row in aggregate_rows}
        ),
        "method_run_counts": dict(
            sorted(Counter(row["method"] for row in aggregate_rows).items())
        ),
        "status_counts": dict(
            sorted(Counter(row["status"] for row in aggregate_rows).items())
        ),
        "model_ready_rows": sum(
            row["model_ready_row_count"] for row in aggregate_rows
        ),
        "invocation": {
            "start_rank": args.start_rank,
            "limit": args.limit,
            "workers": args.workers,
            "methods": args.methods,
            "runs": len(invocation_rows),
        },
        "interpretation": (
            "These outputs estimate automatic corpus yield and prepare an "
            "exploratory downstream dataset. Candidate results cannot tune "
            "the adapter and are not extraction accuracy or predictive "
            "utility evidence before blinded human Gold."
        ),
    }
    (OUTPUT / "formal_batch_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
