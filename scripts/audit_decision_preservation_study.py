from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/decision_preservation_validation_v1.json"


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    config = _json(CONFIG)
    manifest_path = ROOT / config["candidate_manifest"]
    exclusion_path = ROOT / config["exclusion_audit"]
    simulation_path = (
        ROOT
        / config["synthetic_results_policy"]["output_root"]
        / "simulation_audit.json"
    )
    fulltext_config_path = (
        ROOT / "configs/decision_preservation_fulltext_v1.json"
    )
    fulltext_config = (
        _json(fulltext_config_path)
        if fulltext_config_path.exists()
        else {}
    )
    fulltext_audit_path = (
        ROOT / fulltext_config["verification_audit"]
        if fulltext_config
        else None
    )
    fulltext_audit = (
        _json(fulltext_audit_path)
        if fulltext_audit_path and fulltext_audit_path.exists()
        else {}
    )
    anchor_config_path = (
        ROOT / "configs/decision_preservation_anchor_precheck_v1.json"
    )
    anchor_config = (
        _json(anchor_config_path)
        if anchor_config_path.exists()
        else {}
    )
    anchor_audit_path = (
        ROOT / anchor_config["batch_audit"]
        if anchor_config
        else None
    )
    anchor_audit = (
        _json(anchor_audit_path)
        if anchor_audit_path and anchor_audit_path.exists()
        else {}
    )
    with manifest_path.open(encoding="utf-8-sig", newline="") as stream:
        candidates = list(csv.DictReader(stream))
    exclusion = _json(exclusion_path)
    simulation = _json(simulation_path)

    empirical_result_root = (
        ROOT / "results/decision_preservation_v1/empirical"
    )
    synthetic_under_empirical = []
    if empirical_result_root.exists():
        for path in empirical_result_root.rglob("*.json"):
            payload = _json(path)
            if payload.get("artifact_class") == "synthetic_only":
                synthetic_under_empirical.append(
                    str(path.relative_to(ROOT))
                )

    report = {
        "audit_id": "decision_preservation_study_audit_v1",
        "generated_at": config["designed_at"],
        "protocol_status": config["status"],
        "candidate_manifest": config["candidate_manifest"],
        "candidate_manifest_sha256": _sha(manifest_path),
        "candidate_count": len(candidates),
        "target_evaluable_decision_items": config[
            "target_evaluable_decision_items"
        ],
        "candidate_freeze_valid": exclusion["freeze_valid"],
        "historical_paper_id_overlap": exclusion[
            "historical_paper_id_overlap"
        ],
        "historical_doi_overlap": exclusion[
            "historical_doi_overlap"
        ],
        "fulltext_anchor_check_completed_count": int(
            anchor_audit.get("source_paper_count", 0)
        ),
        "verified_fulltext_count": fulltext_audit.get(
            "verified_fulltext_count",
            0,
        ),
        "verified_fulltext_frame_valid": fulltext_audit.get(
            "verification_valid",
            False,
        ),
        "final_agent_input_count": sum(
            row["eligible_for_agent_input"] == "True"
            for row in candidates
        ),
        "decision_item_construction_queue_count": anchor_audit.get(
            "item_construction_queue_count",
            0,
        ),
        "decision_anchor_precheck_valid": anchor_audit.get(
            "precheck_valid",
            False,
        ),
        "synthetic_scenarios_valid": simulation[
            "all_synthetic_only"
        ],
        "synthetic_results_under_empirical_root": (
            synthetic_under_empirical
        ),
        "empirical_validation_status": (
            "pending_independent_decision_item_construction"
        ),
        "paper_accuracy_claim_allowed": False,
        "study_valid": (
            exclusion["freeze_valid"]
            and simulation["all_synthetic_only"]
            and not synthetic_under_empirical
        ),
        "next_machine_step": (
            "construct and freeze one answer-hidden decision question per "
            "queued paper before running Agent and paired baselines"
        ),
        "claim_boundary": config["claim_boundary"],
    }
    output = ROOT / config["study_audit"]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["study_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
