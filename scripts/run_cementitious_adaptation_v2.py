from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from solid_waste_lci_agent.cementitious_adapter import (
    run_cementitious_extraction,
)
from solid_waste_lci_agent.cementitious_schema import CementitiousRunResult
from solid_waste_lci_agent.formal_cementitious import (
    assert_frozen_pipeline,
)
from solid_waste_lci_agent.llm_client import LLMClient
from solid_waste_lci_agent.run_settings import load_run_settings


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = (
    ROOT
    / "data/corpus/discovery/cementitious_v2"
    / "cementitious_adaptation_v2_manifest.csv"
)
CONFIG = ROOT / "configs/cementitious_adaptation_v2.json"
OUTPUT = ROOT / "results/cementitious_adaptation_v2"


def _slug(value: str) -> str:
    return (
        value.replace("https://doi.org/", "")
        .replace("/", "_")
        .replace("(", "")
        .replace(")", "")
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=2)
    return parser.parse_args()


def _run(row: dict[str, str], settings) -> dict:
    source = ROOT / row["source_path"]
    if hashlib.sha256(source.read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError(f"source hash changed: {row['paper_id']}")
    output = OUTPUT / _slug(row["paper_id"]) / "full_agent"
    result_path = output / "run_result.json"
    if result_path.exists():
        result = CementitiousRunResult.model_validate_json(
            result_path.read_text(encoding="utf-8")
        )
    else:
        result = run_cementitious_extraction(
            source,
            output,
            method="full_agent",
            client=LLMClient(
                model=settings.model,
                reasoning_effort=settings.reasoning_effort,
                timeout=settings.model_timeout_seconds,
            ),
            max_retries=settings.max_retries,
            max_source_chars=settings.max_source_chars,
            paper_id=row["paper_id"],
        )
    return {
        "adaptation_rank": int(row["adaptation_rank"]),
        "paper_id": row["paper_id"],
        "baseline_failure_mode": row["baseline_failure_mode"],
        "adapted_status": result.status,
        "extracted_record_count": result.extracted_record_count,
        "compiled_row_count": result.compiled_row_count,
        "model_ready_row_count": result.model_ready_row_count,
        "run_result_path": str(result_path.relative_to(ROOT)),
        "formal_or_unseen_evidence": False,
    }


def main() -> int:
    args = parse_args()
    settings, config_sha256 = load_run_settings(CONFIG)
    rows = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    commits = {row["frozen_code_commit"] for row in rows}
    if len(commits) != 1:
        raise ValueError("adaptation manifest has multiple frozen commits")
    assert_frozen_pipeline(root=ROOT, commit=next(iter(commits)))
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(_run, row, settings): row for row in rows
        }
        outputs = []
        for index, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            outputs.append(result)
            print(
                f"[{index}/{len(rows)}] {result['paper_id']}: "
                f"{result['baseline_failure_mode']} -> "
                f"{result['adapted_status']}, model-ready="
                f"{result['model_ready_row_count']}",
                flush=True,
            )
    outputs.sort(key=lambda row: row["adaptation_rank"])
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / "adaptation_run_manifest.csv").open(
        "w",
        newline="",
        encoding="utf-8",
    ) as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(outputs[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(outputs)
    recovered = sum(row["adapted_status"] != "failed" for row in outputs)
    audit = {
        "status": "adaptation_v2_complete",
        "formal_or_unseen_evidence": False,
        "papers": len(outputs),
        "baseline_all_failed": True,
        "nonfailed_after_adaptation": recovered,
        "nonfailed_rate": recovered / len(outputs),
        "adapted_status_counts": dict(
            sorted(
                Counter(
                    row["adapted_status"] for row in outputs
                ).items()
            )
        ),
        "model_ready_rows": sum(
            row["model_ready_row_count"] for row in outputs
        ),
        "frozen_code_commit": next(iter(commits)),
        "runner_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
        ).strip(),
        "config_sha256": config_sha256,
        "interpretation": (
            "This comparison measures repair success on cases selected from "
            "known v1 failures. It is adaptation evidence, not unseen "
            "generalization or formal prediction validation."
        ),
    }
    (OUTPUT / "adaptation_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
