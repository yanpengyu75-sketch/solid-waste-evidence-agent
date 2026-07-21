from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
EXECUTION = (
    ROOT / "results/evidence_readiness_v3/formal_execution_audit.json"
)
RECONSTRUCTION = (
    ROOT / "results/evidence_readiness_v3/reconstruction_audit.json"
)
DECISION = (
    ROOT / "results/evidence_readiness_v3/decision_robustness_audit.json"
)


def _json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_no_eligible_reports(
    execution: dict[str, Any],
    execution_sha256: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    if not execution.get("frozen_query_conditioned_execution_valid"):
        raise RuntimeError("formal Agent execution is not valid")
    reconstructible = int(
        execution.get("accepted_reconstruction_count", 0)
    )
    decision_ready = int(
        execution.get("decision_stress_test_ready_count", 0)
    )
    if reconstructible or decision_ready:
        raise RuntimeError(
            "eligible claims exist; run the registered reconstruction and "
            "decision workflows instead of recording a null eligibility result"
        )
    common = {
        "generated_at": "2026-07-16",
        "formal_execution_audit": str(EXECUTION.relative_to(ROOT)),
        "formal_execution_audit_sha256": execution_sha256,
        "formal_execution_valid": True,
        "formal_paper_count": execution["present_run_count"],
        "formal_extracted_claim_count": execution[
            "total_extracted_claim_count"
        ],
        "readiness_counts": execution["readiness_counts"],
        "used_for_tuning": False,
        "human_reference_pending": True,
        "formal_accuracy_claim_allowed": False,
    }
    reconstruction = {
        "audit_id": "formal_reported_result_reconstruction_v1",
        "status": "completed_no_eligible_claims",
        **common,
        "eligible_reconstructible_claim_count": reconstructible,
        "reconstruction_attempt_count": 0,
        "interpretation": (
            "The frozen readiness gate accepted no formal claim as "
            "reconstructible, so no reported-result reconstruction was "
            "attempted. This is a formal null eligibility result, not a "
            "technical failure."
        ),
    }
    decision = {
        "audit_id": "formal_decision_robustness_v1",
        "status": "completed_no_eligible_claims",
        **common,
        "eligible_decision_ready_claim_count": decision_ready,
        "decision_stress_test_attempt_count": 0,
        "interpretation": (
            "The frozen readiness gate accepted no formal claim as "
            "decision-stress-test ready, so no ranking or decision "
            "robustness analysis was attempted. This is a pre-registered "
            "no-eligible-claim result."
        ),
    }
    return reconstruction, decision


def main() -> int:
    execution = _json(EXECUTION)
    reconstruction, decision = build_no_eligible_reports(
        execution,
        _sha(EXECUTION),
    )
    for path, payload in (
        (RECONSTRUCTION, reconstruction),
        (DECISION, decision),
    ):
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
