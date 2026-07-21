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


def build_external_audit(
    config_path: Path,
    runs_root: Path,
) -> dict[str, Any]:
    config = read_json(config_path)
    freeze_audit = read_json(
        ROOT
        / config["anchor_root"]
        / "freeze_audit.json"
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

    status_counts: Counter[str] = Counter()
    readiness_counts: Counter[str] = Counter()
    outcome_kind_counts: Counter[str] = Counter()
    review_failure_modes: Counter[str] = Counter()
    paper_rows: list[dict[str, Any]] = []
    anchor_rows: list[dict[str, Any]] = []

    for paper in config["papers"]:
        run_dir = runs_root / paper["paper_id"]
        result_path = run_dir / "claim_run_result.json"
        claims_path = run_dir / "claim_extraction.json"
        source = ROOT / paper["source_path"]
        source_hash_match = (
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
        for item in result["review_items"]:
            lowered = item.casefold()
            if "unverified quote" in lowered:
                review_failure_modes["unverified_quote"] += 1
            elif "conflict" in lowered:
                review_failure_modes["source_conflict"] += 1
            else:
                review_failure_modes["other_review_item"] += 1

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
            value_kind_evidence_recovered = bool(
                matching["values_match"]
                and matching["kind_match"]
                and outcome.evidence.verified
            )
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
                    "value_kind_evidence_recovered": (
                        value_kind_evidence_recovered
                    ),
                    "full_anchor_score_pass": bool(
                        score.comparable and score.within_tolerance
                    ),
                    "score": score.model_dump(mode="json"),
                }
            )

        paper_rows.append(
            {
                "paper_id": paper["paper_id"],
                "doi": paper["doi"],
                "process_family": paper["process_family"],
                "run_present": True,
                "source_hash_match": source_hash_match,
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
    accepted_reconstruction = sum(
        int(row["accepted_reconstruction_count"]) for row in present
    )
    core_unchanged = all(
        row["matches_baseline"] for row in core_rows
    )
    source_hashes_match = all(
        row["source_hash_match"] for row in present
    )
    value_kind_recovered = sum(
        int(row["value_kind_evidence_recovered"])
        for row in anchor_rows
    )
    full_score_pass = sum(
        int(row["full_anchor_score_pass"]) for row in anchor_rows
    )
    execution_valid = bool(
        freeze_audit["all_checks_pass"]
        and core_unchanged
        and len(present) == len(config["papers"])
        and source_hashes_match
    )
    return {
        "evaluation_id": config["evaluation_id"],
        "role": config["role"],
        "baseline_core_commit": baseline,
        "used_for_tuning": False,
        "formal_performance_claim_allowed": False,
        "frozen_external_execution_valid": execution_valid,
        "all_frozen_core_files_still_match_baseline": core_unchanged,
        "all_run_sources_match_frozen_hashes": source_hashes_match,
        "expected_paper_count": len(config["papers"]),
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
        "accepted_reconstruction_count": accepted_reconstruction,
        "reconstruction_coverage": (
            accepted_reconstruction / total_claims
            if total_claims
            else None
        ),
        "decision_stress_test_ready_count": sum(
            int(row["decision_stress_test_ready_count"])
            for row in present
        ),
        "outcome_kind_counts": dict(
            sorted(outcome_kind_counts.items())
        ),
        "review_failure_mode_counts": dict(
            sorted(review_failure_modes.items())
        ),
        "anchor_diagnostics": {
            "frozen_anchor_count": len(anchor_rows),
            "candidate_found_count": sum(
                int(row["anchor_candidate_found"])
                for row in anchor_rows
            ),
            "value_kind_evidence_recovered_count": (
                value_kind_recovered
            ),
            "value_kind_evidence_recovery_fraction": (
                value_kind_recovered / len(anchor_rows)
                if anchor_rows
                else None
            ),
            "full_anchor_score_pass_count": full_score_pass,
            "full_anchor_score_pass_fraction": (
                full_score_pass / len(anchor_rows)
                if anchor_rows
                else None
            ),
            "anchors": anchor_rows,
        },
        "core_files": core_rows,
        "papers": paper_rows,
        "interpretation": (
            "This is a frozen external anchor challenge, not a final accuracy "
            "estimate. Value-kind-evidence recovery measures whether the "
            "pre-frozen target was represented with the correct outcome type "
            "and values. Full score pass additionally requires exact unit and "
            "basis compatibility under the current strict scorer."
        ),
        "claim_boundary": config["claim_boundary"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Audit frozen external common-claim Agent runs without using "
            "their anchors at runtime."
        )
    )
    parser.add_argument(
        "--config",
        default="configs/evidence_readiness_external_challenge_v1.json",
    )
    parser.add_argument(
        "--runs-root",
        default="results/claim_readiness_external_challenge_v1",
    )
    parser.add_argument(
        "--output",
        default=(
            "results/claim_readiness_external_challenge_v1/"
            "external_challenge_audit.json"
        ),
    )
    args = parser.parse_args()
    audit = build_external_audit(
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
    return 0 if audit["frozen_external_execution_valid"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
