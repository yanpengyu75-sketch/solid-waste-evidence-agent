from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
from typing import Any

try:
    from scripts.audit_claim_readiness_development import (
        select_anchor_candidate,
        sha256_file,
    )
    from scripts.freeze_claim_external_challenge import (
        FROZEN_CORE_FILES,
        _current_blob,
        _git_blob,
    )
except ModuleNotFoundError:
    from audit_claim_readiness_development import (
        select_anchor_candidate,
        sha256_file,
    )
    from freeze_claim_external_challenge import (
        FROZEN_CORE_FILES,
        _current_blob,
        _git_blob,
    )
from solid_waste_lci_agent.claim_validation import (
    score_outcome_against_anchor,
)
from solid_waste_lci_agent.evidence_readiness import (
    ClaimReadinessInput,
    ReportedOutcome,
)


ROOT = Path(__file__).resolve().parents[1]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_claims(path: Path) -> list[ClaimReadinessInput]:
    payload = read_json(path)
    return [
        ClaimReadinessInput.model_validate(item)
        for item in payload["claims"]
    ]


def build_external_v2_audit(
    config_path: Path,
    runs_root: Path,
) -> dict[str, Any]:
    config = read_json(config_path)
    freeze_audit = read_json(
        ROOT / config["anchor_root"] / "freeze_audit.json"
    )
    baseline = config["baseline_core_commit"]
    core_rows = [
        {
            "path": path,
            "baseline_blob": _git_blob(baseline, path),
            "current_blob": _current_blob(path),
            "matches_baseline": (
                _git_blob(baseline, path) == _current_blob(path)
            ),
        }
        for path in FROZEN_CORE_FILES
    ]
    evaluation_rows = [
        {
            "path": item["path"],
            "frozen_sha256": item["sha256"],
            "current_sha256": sha256_file(ROOT / item["path"]),
            "matches_frozen": (
                item["sha256"] == sha256_file(ROOT / item["path"])
            ),
        }
        for item in freeze_audit.get("frozen_evaluation_files", [])
    ]

    status_counts: Counter[str] = Counter()
    readiness_counts: Counter[str] = Counter()
    outcome_kind_counts: Counter[str] = Counter()
    paper_rows: list[dict[str, Any]] = []
    anchor_rows: list[dict[str, Any]] = []

    for paper in config["papers"]:
        run_dir = runs_root / paper["paper_id"]
        result_path = run_dir / "claim_run_result.json"
        claims_path = run_dir / "claim_extraction.json"
        source = ROOT / paper["source_path"]
        source_hash_match = bool(
            source.exists()
            and sha256_file(source) == paper["source_sha256"]
        )
        if not result_path.exists() or not claims_path.exists():
            paper_rows.append(
                {
                    "paper_id": paper["paper_id"],
                    "run_present": False,
                    "source_hash_match": source_hash_match,
                }
            )
            continue

        result = read_json(result_path)
        claims = _load_claims(claims_path)
        status_counts[result["status"]] += 1
        readiness_counts.update(result["readiness_counts"])
        for claim in claims:
            if claim.reported_outcome is not None:
                outcome_kind_counts[claim.reported_outcome.kind] += 1

        anchor_payload = read_json(ROOT / paper["anchor_path"])
        reference = ReportedOutcome.model_validate(
            anchor_payload["reference_outcome"]
        )
        candidate, matching = select_anchor_candidate(
            claims,
            anchor_payload["claim_keywords"],
            reference,
        )
        if candidate is None or candidate.reported_outcome is None:
            anchor_rows.append(
                {
                    "paper_id": paper["paper_id"],
                    "anchor_id": anchor_payload["anchor_id"],
                    "reference_kind": reference.kind,
                    "anchor_candidate_found": False,
                    "matching": matching,
                    "value_kind_evidence_recovered": False,
                    "full_anchor_score_pass": False,
                    "score": None,
                }
            )
        else:
            outcome = candidate.reported_outcome
            score = score_outcome_against_anchor(outcome, reference)
            anchor_rows.append(
                {
                    "paper_id": paper["paper_id"],
                    "anchor_id": anchor_payload["anchor_id"],
                    "reference_kind": reference.kind,
                    "anchor_candidate_found": True,
                    "candidate_claim_id": candidate.claim_id,
                    "candidate_kind": outcome.kind,
                    "candidate_values": outcome.values,
                    "matching": matching,
                    "value_kind_evidence_recovered": bool(
                        matching["values_match"]
                        and matching["kind_match"]
                        and outcome.evidence.verified
                    ),
                    "full_anchor_score_pass": bool(
                        score.comparable and score.within_tolerance
                    ),
                    "score": score.model_dump(mode="json"),
                }
            )

        question_match = (
            result.get("scientific_question")
            == paper["scientific_question"]
        )
        max_claims_match = result.get("max_claims") == paper["max_claims"]
        paper_rows.append(
            {
                "paper_id": paper["paper_id"],
                "doi": paper["doi"],
                "process_stratum": paper["process_stratum"],
                "process_family": paper["process_family"],
                "run_present": True,
                "source_hash_match": source_hash_match,
                "scientific_question_matches_frozen_config": question_match,
                "max_claims_matches_frozen_config": max_claims_match,
                "status": result["status"],
                "model_mode": result["model_mode"],
                "model_id": result["model_id"],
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
    total_claims = sum(
        int(row["extracted_claim_count"]) for row in present
    )
    verified_claims = sum(
        int(row["evidence_verified_claim_count"]) for row in present
    )
    execution_valid = bool(
        freeze_audit["all_checks_pass"]
        and all(row["matches_baseline"] for row in core_rows)
        and all(row["matches_frozen"] for row in evaluation_rows)
        and len(present) == len(config["papers"])
        and all(row["source_hash_match"] for row in present)
        and all(
            row["scientific_question_matches_frozen_config"]
            and row["max_claims_matches_frozen_config"]
            for row in present
        )
    )
    return {
        "evaluation_id": config["evaluation_id"],
        "role": config["role"],
        "baseline_core_commit": baseline,
        "used_for_tuning": False,
        "formal_performance_claim_allowed": False,
        "frozen_query_conditioned_execution_valid": execution_valid,
        "expected_paper_count": len(config["papers"]),
        "present_run_count": len(present),
        "process_stratum_count": len(
            {row["process_stratum"] for row in present}
        ),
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
        "accepted_reconstruction_count": sum(
            int(row["accepted_reconstruction_count"]) for row in present
        ),
        "decision_stress_test_ready_count": sum(
            int(row["decision_stress_test_ready_count"])
            for row in present
        ),
        "outcome_kind_counts": dict(sorted(outcome_kind_counts.items())),
        "anchor_diagnostics": {
            "frozen_anchor_count": len(anchor_rows),
            "candidate_found_count": sum(
                int(row["anchor_candidate_found"])
                for row in anchor_rows
            ),
            "value_kind_evidence_recovered_count": sum(
                int(row["value_kind_evidence_recovered"])
                for row in anchor_rows
            ),
            "full_anchor_score_pass_count": sum(
                int(row["full_anchor_score_pass"])
                for row in anchor_rows
            ),
            "anchors": anchor_rows,
        },
        "core_files": core_rows,
        "frozen_evaluation_files": evaluation_rows,
        "papers": paper_rows,
        "interpretation": (
            "This prospective challenge scores only answers to scientific "
            "questions frozen before runtime. It may support exact anchor "
            "recovery and fail-closed diagnostics on these six external "
            "papers. It is not a field-wide accuracy estimate and does not "
            "establish universal solid-waste generalization."
        ),
        "claim_boundary": config["claim_boundary"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Audit the frozen query-conditioned external challenge v2."
        )
    )
    parser.add_argument(
        "--config",
        default="configs/evidence_readiness_external_challenge_v2.json",
    )
    parser.add_argument(
        "--runs-root",
        default="results/claim_readiness_external_challenge_v2",
    )
    parser.add_argument(
        "--output",
        default=(
            "results/claim_readiness_external_challenge_v2/"
            "external_challenge_audit.json"
        ),
    )
    args = parser.parse_args()
    audit = build_external_v2_audit(
        ROOT / args.config,
        ROOT / args.runs_root,
    )
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return (
        0
        if audit["frozen_query_conditioned_execution_valid"]
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
