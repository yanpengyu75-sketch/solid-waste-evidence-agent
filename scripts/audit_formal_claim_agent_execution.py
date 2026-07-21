from __future__ import annotations

import csv
import hashlib
import json
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

try:
    from scripts.audit_claim_readiness_development import (
        select_anchor_candidate,
    )
    from scripts.freeze_claim_external_challenge import FROZEN_CORE_FILES
except ModuleNotFoundError:
    from audit_claim_readiness_development import (
        select_anchor_candidate,
    )
    from freeze_claim_external_challenge import FROZEN_CORE_FILES

from solid_waste_lci_agent.claim_validation import (
    score_outcome_against_anchor,
)
from solid_waste_lci_agent.evidence_readiness import (
    ClaimReadinessInput,
    ReportedOutcome,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/evidence_readiness_formal_agent_run_v1.json"


def _json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _git_blob(commit: str, path: str) -> str:
    return subprocess.check_output(
        ["git", "rev-parse", f"{commit}:{path}"],
        cwd=ROOT,
        text=True,
    ).strip()


def _current_blob(path: str) -> str:
    return subprocess.check_output(
        ["git", "hash-object", path],
        cwd=ROOT,
        text=True,
    ).strip()


def _claims(path: Path) -> list[ClaimReadinessInput]:
    payload = _json(path)
    return [
        ClaimReadinessInput.model_validate(item)
        for item in payload["claims"]
    ]


def build_audit() -> dict[str, Any]:
    config = _json(CONFIG)
    manifest_path = ROOT / config["agent_input_manifest"]
    freeze_path = ROOT / config["agent_input_freeze_audit"]
    freeze = _json(freeze_path)
    with manifest_path.open(
        encoding="utf-8-sig",
        newline="",
    ) as stream:
        rows = list(csv.DictReader(stream))
    output_root = ROOT / config["agent_output_root"]
    packet_root = ROOT / config["question_packet_root"]
    core_rows = [
        {
            "path": path,
            "frozen_blob": _git_blob(
                config["agent_core_commit"],
                path,
            ),
            "current_blob": _current_blob(path),
            "matches_frozen_commit": (
                _git_blob(config["agent_core_commit"], path)
                == _current_blob(path)
            ),
        }
        for path in FROZEN_CORE_FILES
    ]
    errors: list[str] = []
    status_counts: Counter[str] = Counter()
    readiness_counts: Counter[str] = Counter()
    outcome_kind_counts: Counter[str] = Counter()
    paper_rows: list[dict[str, Any]] = []
    diagnostic_rows: list[dict[str, Any]] = []
    total_claims = 0
    verified_claims = 0
    reconstruction_acceptances = 0
    decision_acceptances = 0
    for row in rows:
        paper_id = row["paper_id"]
        run_dir = output_root / paper_id
        result_path = run_dir / "claim_run_result.json"
        claims_path = run_dir / "claim_extraction.json"
        readiness_path = run_dir / "readiness_results.json"
        source = ROOT / row["source_path"]
        source_hash_match = (
            source.exists() and _sha(source) == row["source_sha256"]
        )
        if not result_path.exists():
            errors.append(f"run_missing:{paper_id}")
            paper_rows.append(
                {
                    "paper_id": paper_id,
                    "run_present": False,
                    "source_hash_match": source_hash_match,
                }
            )
            continue
        result = _json(result_path)
        status_counts[result["status"]] += 1
        question_match = (
            result.get("scientific_question")
            == row["scientific_question"]
        )
        max_claims_match = (
            int(result.get("max_claims", -1))
            == int(row["max_claims"])
        )
        model_match = (
            result.get("model_id") == config["model"]
        )
        claims: list[ClaimReadinessInput] = []
        if claims_path.exists():
            claims = _claims(claims_path)
        readiness = _json(readiness_path) if readiness_path.exists() else []
        total_claims += len(claims)
        verified_claims += int(
            result["evidence_verified_claim_count"]
        )
        reconstruction_acceptances += int(
            result["accepted_reconstruction_count"]
        )
        decision_acceptances += int(
            result["decision_stress_test_ready_count"]
        )
        readiness_counts.update(result["readiness_counts"])
        for claim in claims:
            if claim.reported_outcome is not None:
                outcome_kind_counts[claim.reported_outcome.kind] += 1

        packet = _json(packet_root / paper_id / "question_packet.json")
        reference = ReportedOutcome.model_validate(
            packet["reference_outcome"]
        )
        candidate, matching = select_anchor_candidate(
            claims,
            packet["required_keywords"],
            reference,
        )
        if candidate is None or candidate.reported_outcome is None:
            candidate_found = False
            provisional_recovered = False
            full_score_pass = False
            score = None
            candidate_claim_id = None
        else:
            candidate_found = True
            outcome = candidate.reported_outcome
            score_object = score_outcome_against_anchor(
                outcome,
                reference,
            )
            provisional_recovered = bool(
                matching["values_match"]
                and matching["kind_match"]
                and outcome.evidence.verified
            )
            full_score_pass = bool(
                score_object.comparable
                and score_object.within_tolerance
            )
            score = score_object.model_dump(mode="json")
            candidate_claim_id = candidate.claim_id
        unsafe_acceptance = bool(
            result["accepted_reconstruction_count"] > 0
            and not full_score_pass
        )
        diagnostic_rows.append(
            {
                "paper_id": paper_id,
                "candidate_found": candidate_found,
                "candidate_claim_id": candidate_claim_id,
                "matching": matching,
                "provisional_value_kind_evidence_recovered": (
                    provisional_recovered
                ),
                "full_provisional_anchor_score_pass": full_score_pass,
                "unsafe_reconstruction_acceptance_relative_to_"
                "provisional_anchor": unsafe_acceptance,
                "score": score,
            }
        )
        paper_rows.append(
            {
                "paper_id": paper_id,
                "doi": row["doi"],
                "process_family": row["process_family"],
                "run_present": True,
                "source_hash_match": source_hash_match,
                "scientific_question_matches_frozen_input": (
                    question_match
                ),
                "max_claims_matches_frozen_input": max_claims_match,
                "model_matches_frozen_protocol": model_match,
                "status": result["status"],
                "extracted_claim_count": result[
                    "extracted_claim_count"
                ],
                "evidence_verified_claim_count": result[
                    "evidence_verified_claim_count"
                ],
                "accepted_reconstruction_count": result[
                    "accepted_reconstruction_count"
                ],
                "decision_stress_test_ready_count": result[
                    "decision_stress_test_ready_count"
                ],
                "readiness_counts": result["readiness_counts"],
            }
        )
    present = [row for row in paper_rows if row["run_present"]]
    execution_valid = bool(
        freeze["freeze_valid"]
        and _sha(manifest_path)
        == freeze["agent_input_manifest_sha256"]
        and all(row["matches_frozen_commit"] for row in core_rows)
        and len(present) == len(rows)
        and all(
            row["source_hash_match"]
            and row["scientific_question_matches_frozen_input"]
            and row["max_claims_matches_frozen_input"]
            and row["model_matches_frozen_protocol"]
            for row in present
        )
    )
    return {
        "evaluation_id": config["evaluation_id"],
        "generated_at": "2026-07-16",
        "agent_core_commit": config["agent_core_commit"],
        "agent_input_manifest_sha256": _sha(manifest_path),
        "agent_input_manifest_hash_matches_freeze": (
            _sha(manifest_path)
            == freeze["agent_input_manifest_sha256"]
        ),
        "frozen_query_conditioned_execution_valid": execution_valid,
        "expected_paper_count": len(rows),
        "present_run_count": len(present),
        "process_family_count": len(
            {row["process_family"] for row in present}
        ),
        "status_counts": dict(sorted(status_counts.items())),
        "total_extracted_claim_count": total_claims,
        "evidence_verified_claim_count": verified_claims,
        "outcome_evidence_verified_fraction": (
            verified_claims / total_claims if total_claims else None
        ),
        "readiness_counts": dict(sorted(readiness_counts.items())),
        "accepted_reconstruction_count": reconstruction_acceptances,
        "decision_stress_test_ready_count": decision_acceptances,
        "outcome_kind_counts": dict(sorted(outcome_kind_counts.items())),
        "provisional_anchor_diagnostics": {
            "machine_provisional_not_gold": True,
            "formal_accuracy_claim_allowed": False,
            "packet_count": len(diagnostic_rows),
            "candidate_found_count": sum(
                row["candidate_found"] for row in diagnostic_rows
            ),
            "provisional_value_kind_evidence_recovered_count": sum(
                row[
                    "provisional_value_kind_evidence_recovered"
                ]
                for row in diagnostic_rows
            ),
            "full_provisional_anchor_score_pass_count": sum(
                row["full_provisional_anchor_score_pass"]
                for row in diagnostic_rows
            ),
            "unsafe_reconstruction_acceptance_count": sum(
                row[
                    "unsafe_reconstruction_acceptance_relative_to_"
                    "provisional_anchor"
                ]
                for row in diagnostic_rows
            ),
            "papers": diagnostic_rows,
        },
        "agent_core_files": core_rows,
        "papers": paper_rows,
        "error_count": len(errors),
        "errors": errors,
        "used_for_tuning": False,
        "formal_accuracy_claim_allowed": False,
        "human_reference_pending": True,
        "claim_boundary": config["claim_boundary"],
    }


def main() -> int:
    config = _json(CONFIG)
    output = ROOT / config["formal_execution_audit"]
    report = build_audit()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return (
        0
        if report["frozen_query_conditioned_execution_valid"]
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
