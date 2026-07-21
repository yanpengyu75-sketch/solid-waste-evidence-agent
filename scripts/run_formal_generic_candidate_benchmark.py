from __future__ import annotations

import argparse
import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path

from solid_waste_lci_agent.generic_agent import run_generic_agent
from solid_waste_lci_agent.llm_client import LLMClient
from solid_waste_lci_agent.run_settings import (
    load_run_settings,
    settings_payload,
)


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data/corpus/formal_generic_evaluation_candidate_manifest.csv"
OUTPUT = ROOT / "results/formal_generic_evaluation_v1"
DEFAULT_CONFIG = ROOT / "configs/formal_generic_evaluation_run_v1.json"


def _slug(value: str) -> str:
    return (
        value.replace("https://doi.org/", "")
        .replace("/", "_")
        .replace("(", "")
        .replace(")", "")
    )


def _git_is_ancestor(commit: str) -> bool:
    if not commit or commit == "NEXT_COMMIT":
        return False
    return (
        subprocess.run(
            ["git", "merge-base", "--is-ancestor", commit, "HEAD"],
            cwd=ROOT,
            capture_output=True,
        ).returncode
        == 0
    )


def _git_head() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        text=True,
    ).strip()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Run the frozen generic-evaluation papers without using their "
            "outputs for tuning. Defaults come from the versioned run "
            "configuration."
        )
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--model", default=None)
    parser.add_argument("--reasoning-effort", default=None)
    parser.add_argument("--model-timeout", type=int, default=None)
    parser.add_argument("--max-source-chars", type=int, default=None)
    parser.add_argument("--max-retries", type=int, default=None)
    parser.add_argument(
        "--allow-nonformal-override",
        action="store_true",
        help=(
            "Allow settings that differ from the frozen config. The audit "
            "will mark the resulting batch non-formal."
        ),
    )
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
    if overrides and not args.allow_nonformal_override:
        raise ValueError(
            "Formal run settings are frozen. Remove overrides or pass "
            "--allow-nonformal-override; overridden runs cannot be formal."
        )
    resolved = settings.model_copy(update=overrides)
    formal_execution = not overrides
    runner_commit = _git_head()
    rows = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    OUTPUT.mkdir(parents=True, exist_ok=True)
    client = LLMClient(
        model=resolved.model,
        reasoning_effort=resolved.reasoning_effort,
        timeout=resolved.model_timeout_seconds,
    )
    run_rows = []
    for index, row in enumerate(rows, start=1):
        source = ROOT / row["source_path"]
        digest = hashlib.sha256(source.read_bytes()).hexdigest()
        if digest != row["sha256"]:
            raise ValueError(f"source hash changed: {row['paper_id']}")
        if not _git_is_ancestor(row["freeze_commit"]):
            raise ValueError(
                f"freeze commit is not an ancestor: {row['paper_id']}"
            )
        output = OUTPUT / _slug(row["paper_id"])
        result_path = output / "run_result.json"
        if result_path.exists():
            result = json.loads(result_path.read_text(encoding="utf-8"))
            resumed = True
        else:
            model_result = run_generic_agent(
                source,
                output,
                client=client,
                max_retries=resolved.max_retries,
                max_source_chars=resolved.max_source_chars,
            )
            result = model_result.model_dump(mode="json")
            resumed = False
        run_rows.append(
            {
                "paper_id": row["paper_id"],
                "doi": row["doi"],
                "process_family": row["process_family"],
                "source_sha256": digest,
                "freeze_commit": row["freeze_commit"],
                "run_status": result["status"],
                "selected_archetype": result["selected_archetype"],
                "model_mode": result["model_mode"],
                "model_id": result["model_id"],
                "reasoning_effort": resolved.reasoning_effort,
                "model_timeout_seconds": resolved.model_timeout_seconds,
                "max_source_chars": resolved.max_source_chars,
                "max_retries": resolved.max_retries,
                "runner_commit": runner_commit,
                "run_config_sha256": config_sha256,
                "run_result_path": str(result_path.relative_to(ROOT)),
                "resumed_existing_run": resumed,
                "eligible_for_tuning": False,
                "formal_execution": formal_execution,
                "human_gold_status": "not_annotated",
            }
        )
        print(
            f"[{index}/{len(rows)}] {row['paper_id']}: "
            f"{result['status']} / {result['selected_archetype']}",
            flush=True,
        )
    with (OUTPUT / "run_manifest.csv").open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(run_rows[0]),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(run_rows)
    audit = {
        "status": (
            "model_runs_complete_pending_blinded_human_gold"
            if formal_execution
            else "nonformal_model_runs_complete"
        ),
        "papers": len(run_rows),
        "process_families": len(
            {row["process_family"] for row in run_rows}
        ),
        "run_status_counts": dict(
            sorted(Counter(row["run_status"] for row in run_rows).items())
        ),
        "formal_rq1_supported": False,
        "formal_execution": formal_execution,
        "may_modify_generic_core": False,
        "human_gold_status": "not_annotated",
        "runner_commit": runner_commit,
        "run_settings": settings_payload(
            resolved,
            config_path=str(args.config.relative_to(ROOT)),
            config_sha256=config_sha256,
        ),
        "settings_overrides": overrides,
        "interpretation": (
            "Model runs were executed after the paper list and hashes were "
            "frozen. Their outputs cannot be used to tune the generic core. "
            "RQ1 remains unsupported until blinded human Gold is completed "
            "and scored."
        ),
    }
    (OUTPUT / "run_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
