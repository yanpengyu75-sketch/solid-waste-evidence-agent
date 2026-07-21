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
    FORMAL_PIPELINE_PATHS,
    assert_frozen_pipeline,
)
from solid_waste_lci_agent.llm_client import LLMClient
from solid_waste_lci_agent.run_settings import load_run_settings


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / (
    "data/corpus/discovery/cementitious_v3_checkpoint/"
    "cementitious_checkpoint_v3_manifest.csv"
)
CONFIG = ROOT / "configs/cementitious_checkpoint_v3.json"
OUTPUT = ROOT / "results/cementitious_checkpoint_v3"
CHECKPOINT_PATHS = FORMAL_PIPELINE_PATHS + [
    "configs/cementitious_checkpoint_v3.json",
    "scripts/freeze_cementitious_checkpoint_v3.py",
    "scripts/recover_cementitious_checkpoint_v3.py",
    "scripts/run_cementitious_checkpoint_v3.py",
    "scripts/assemble_cementitious_checkpoint_v3.py",
    "scripts/run_cementitious_checkpoint_v3_learning_curve.py",
]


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
    parser.add_argument(
        "--manifest",
        default=str(MANIFEST.relative_to(ROOT)),
    )
    parser.add_argument(
        "--config",
        default=str(CONFIG.relative_to(ROOT)),
    )
    parser.add_argument(
        "--output-dir",
        default=str(OUTPUT.relative_to(ROOT)),
    )
    parser.add_argument(
        "--pipeline-path",
        action="append",
        default=[],
        help=(
            "Additional repository-relative path that must remain identical "
            "to the frozen commit. Repeat for multiple paths."
        ),
    )
    return parser.parse_args()


def _run(
    row: dict[str, str],
    settings,
    output_root: Path,
) -> dict:
    source = ROOT / row["source_path"]
    if hashlib.sha256(source.read_bytes()).hexdigest() != row["sha256"]:
        raise ValueError(f"source hash changed: {row['paper_id']}")
    output = output_root / _slug(row["paper_id"]) / "full_agent"
    result_path = output / "run_result.json"
    result = None
    if result_path.exists():
        cached = CementitiousRunResult.model_validate_json(
            result_path.read_text(encoding="utf-8")
        )
        if cached.status != "failed":
            result = cached
        else:
            result_path.unlink()
    if result is None:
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
        "selection_rank": int(row["selection_rank"]),
        "paper_id": row["paper_id"],
        "adaptation_or_development_seen": "false",
        "status": result.status,
        "extracted_record_count": result.extracted_record_count,
        "compiled_row_count": result.compiled_row_count,
        "model_ready_row_count": result.model_ready_row_count,
        "run_result_path": str(result_path.relative_to(ROOT)),
        "formal_accuracy_evidence": "false",
        "downstream_utility_evidence": "false",
    }


def main() -> int:
    args = parse_args()
    manifest_path = (ROOT / args.manifest).resolve()
    config_path = (ROOT / args.config).resolve()
    output_root = (ROOT / args.output_dir).resolve()
    settings, config_sha256 = load_run_settings(config_path)
    rows = list(csv.DictReader(manifest_path.open(encoding="utf-8-sig")))
    commits = {row["frozen_code_commit"] for row in rows}
    if len(commits) != 1:
        raise ValueError("checkpoint manifest has multiple frozen commits")
    frozen_commit = next(iter(commits))
    assert_frozen_pipeline(
        root=ROOT,
        commit=frozen_commit,
        paths=sorted(
            set(
                CHECKPOINT_PATHS
                + [
                    str(config_path.relative_to(ROOT)),
                    *args.pipeline_path,
                ]
            )
        ),
    )
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = {
            executor.submit(
                _run,
                row,
                settings,
                output_root,
            ): row
            for row in rows
        }
        outputs = []
        for index, future in enumerate(as_completed(futures), start=1):
            result = future.result()
            outputs.append(result)
            print(
                f"[{index}/{len(rows)}] {result['paper_id']}: "
                f"{result['status']}, model-ready="
                f"{result['model_ready_row_count']}",
                flush=True,
            )
    outputs.sort(key=lambda row: row["selection_rank"])
    output_root.mkdir(parents=True, exist_ok=True)
    run_manifest_path = output_root / "checkpoint_run_manifest.csv"
    with run_manifest_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(outputs[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(outputs)
    audit = {
        "status": "sequential_checkpoint_extraction_complete",
        "papers": len(outputs),
        "status_counts": dict(
            sorted(Counter(row["status"] for row in outputs).items())
        ),
        "extracted_record_count": sum(
            row["extracted_record_count"] for row in outputs
        ),
        "compiled_row_count": sum(
            row["compiled_row_count"] for row in outputs
        ),
        "model_ready_row_count": sum(
            row["model_ready_row_count"] for row in outputs
        ),
        "frozen_code_commit": frozen_commit,
        "runner_commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            text=True,
        ).strip(),
        "config_sha256": config_sha256,
        "formal_accuracy_evidence": False,
        "downstream_utility_evidence": False,
        "claim_boundary": settings.claim_boundary,
    }
    (output_root / "checkpoint_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
