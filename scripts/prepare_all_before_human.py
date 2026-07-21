from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "results/automation_before_human_v1/execution_audit.json"


STEPS = [
    {
        "name": "sample_size_planning",
        "command": ["scripts/plan_sample_sizes.py"],
        "allowed_return_codes": [0],
        "model_run": False,
    },
    {
        "name": "formal_generic_model_runs",
        "command": ["scripts/run_formal_generic_candidate_benchmark.py"],
        "allowed_return_codes": [0],
        "model_run": True,
    },
    {
        "name": "formal_generic_scoring_preparation",
        "command": ["scripts/score_formal_generic_evaluation.py"],
        "allowed_return_codes": [0, 2],
        "model_run": False,
    },
    {
        "name": "cementitious_development_model_runs",
        "command": ["scripts/run_cementitious_development_batch.py"],
        "allowed_return_codes": [0],
        "model_run": True,
    },
    {
        "name": "cementitious_dataset_assembly",
        "command": ["scripts/assemble_cementitious_development_datasets.py"],
        "allowed_return_codes": [0],
        "model_run": False,
    },
    {
        "name": "cementitious_development_audit",
        "command": ["scripts/audit_cementitious_development_runs.py"],
        "allowed_return_codes": [0],
        "model_run": False,
    },
    {
        "name": "generic_ablation_preparation",
        "command": ["scripts/run_generic_ablation_study.py"],
        "allowed_return_codes": [0, 2],
        "model_run": False,
    },
    {
        "name": "corpus_guardrails",
        "command": ["scripts/validate_corpus_study.py"],
        "allowed_return_codes": [0],
        "model_run": False,
    },
    {
        "name": "study_track_guardrails",
        "command": ["scripts/validate_study_tracks.py"],
        "allowed_return_codes": [0],
        "model_run": False,
    },
    {
        "name": "automatic_artifact_hash_audit",
        "command": ["scripts/audit_automatic_artifacts.py"],
        "allowed_return_codes": [0],
        "model_run": False,
    },
    {
        "name": "prepublication_readiness",
        "command": ["scripts/audit_prepublication_readiness.py"],
        "allowed_return_codes": [0, 2],
        "model_run": False,
    },
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Complete every registered automatic preparation step before "
            "requesting blinded human Reference or Gold."
        )
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-model-runs", action="store_true")
    return parser.parse_args()


def selected_steps(*, skip_model_runs: bool) -> list[dict]:
    return [
        step
        for step in STEPS
        if not (skip_model_runs and step["model_run"])
    ]


def main() -> int:
    args = parse_args()
    steps = selected_steps(skip_model_runs=args.skip_model_runs)
    if args.dry_run:
        print(
            json.dumps(
                {
                    "status": "dry_run",
                    "steps": [step["name"] for step in steps],
                    "human_annotation_included": False,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    results = []
    failed = False
    for index, step in enumerate(steps, start=1):
        command = [
            str(ROOT / ".venv/bin/python"),
            *step["command"],
        ]
        started = time.monotonic()
        process = subprocess.run(
            command,
            cwd=ROOT,
            env={
                **dict(__import__("os").environ),
                "PYTHONPATH": "src",
            },
        )
        duration = time.monotonic() - started
        accepted = process.returncode in step["allowed_return_codes"]
        results.append(
            {
                "step": step["name"],
                "command": command,
                "return_code": process.returncode,
                "accepted_return_code": accepted,
                "duration_seconds": round(duration, 3),
            }
        )
        print(
            f"[{index}/{len(steps)}] {step['name']}: "
            f"{'ok' if accepted else 'failed'}",
            flush=True,
        )
        if not accepted:
            failed = True
            break
    report = {
        "status": (
            "automatic_preparation_complete_or_waiting_only_on_human"
            if not failed
            else "automatic_preparation_failed"
        ),
        "human_annotation_executed": False,
        "human_annotation_is_final_stage": True,
        "steps": results,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not failed else 2


if __name__ == "__main__":
    raise SystemExit(main())
