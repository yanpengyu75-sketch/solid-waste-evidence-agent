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
except ModuleNotFoundError:
    from audit_claim_readiness_development import (
        select_anchor_candidate,
        sha256_file,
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


def _extract_dropped_claims(result: dict[str, Any]) -> list[dict[str, Any]]:
    dropped: list[dict[str, Any]] = []
    for event in result.get("audit_log", []):
        if event.get("event") != "extract_claims":
            continue
        for item in event.get("dropped_claims", []):
            if isinstance(item, dict):
                dropped.append(item)
            else:
                dropped.append({"detail": str(item)})
    return dropped


def _cross_metric_replicate_reason(
    claim: ClaimReadinessInput,
) -> str | None:
    outcome = claim.reported_outcome
    if outcome is None or outcome.kind != "replicates":
        return None
    text = " ".join(
        [
            claim.claim_text.value or "",
            claim.claim_text.evidence.quote,
            outcome.evidence.quote,
        ]
    ).casefold()
    metric_pairs = (
        ("conversion", "selectivity"),
        ("yield", "purity"),
        ("yield", "selectivity"),
        ("recovery", "purity"),
    )
    for left, right in metric_pairs:
        if left in text and right in text:
            return f"{left}_and_{right}"
    return None


def _anchor_row(
    *,
    paper_id: str,
    claims: list[ClaimReadinessInput],
    anchor_payload: dict[str, Any],
) -> dict[str, Any]:
    reference = ReportedOutcome.model_validate(
        anchor_payload["reference_outcome"]
    )
    candidate, matching = select_anchor_candidate(
        claims,
        anchor_payload["claim_keywords"],
        reference,
    )
    if candidate is None or candidate.reported_outcome is None:
        return {
            "paper_id": paper_id,
            "anchor_id": anchor_payload["anchor_id"],
            "reference_kind": reference.kind,
            "anchor_candidate_found": False,
            "matching": matching,
            "value_kind_evidence_recovered": False,
            "full_anchor_score_pass": False,
            "score": None,
        }

    outcome = candidate.reported_outcome
    score = score_outcome_against_anchor(outcome, reference)
    return {
        "paper_id": paper_id,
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


def summarize_run_root(
    *,
    stage_id: str,
    runs_root: Path,
    paper_config: dict[str, Any],
) -> dict[str, Any]:
    status_counts: Counter[str] = Counter()
    readiness_counts: Counter[str] = Counter()
    outcome_kind_counts: Counter[str] = Counter()
    verification_note_counts: Counter[str] = Counter()
    cross_metric_replicate_counts: Counter[str] = Counter()
    papers: list[dict[str, Any]] = []
    anchors: list[dict[str, Any]] = []
    dropped_claims: list[dict[str, Any]] = []

    for paper in paper_config["papers"]:
        paper_id = paper["paper_id"]
        run_dir = runs_root / paper_id
        result_path = run_dir / "claim_run_result.json"
        claims_path = run_dir / "claim_extraction.json"
        source = ROOT / paper["source_path"]
        source_hash_match = bool(
            source.exists()
            and sha256_file(source) == paper["source_sha256"]
        )
        if not result_path.exists() or not claims_path.exists():
            papers.append(
                {
                    "paper_id": paper_id,
                    "run_present": False,
                    "source_hash_match": source_hash_match,
                }
            )
            continue

        result = read_json(result_path)
        claims = _load_claims(claims_path)
        status_counts[result["status"]] += 1
        readiness_counts.update(result["readiness_counts"])
        run_dropped = _extract_dropped_claims(result)
        dropped_claims.extend(
            {"paper_id": paper_id, **item} for item in run_dropped
        )

        paper_cross_metric_replicates: list[dict[str, str]] = []
        for claim in claims:
            outcome = claim.reported_outcome
            if outcome is None:
                continue
            outcome_kind_counts[outcome.kind] += 1
            note = outcome.evidence.verification_note or "not_reported"
            verification_note_counts[note] += 1
            reason = _cross_metric_replicate_reason(claim)
            if reason is not None:
                cross_metric_replicate_counts[reason] += 1
                paper_cross_metric_replicates.append(
                    {"claim_id": claim.claim_id, "reason": reason}
                )

        anchor_payload = read_json(ROOT / paper["anchor_path"])
        anchors.append(
            _anchor_row(
                paper_id=paper_id,
                claims=claims,
                anchor_payload=anchor_payload,
            )
        )
        papers.append(
            {
                "paper_id": paper_id,
                "doi": paper["doi"],
                "process_family": paper["process_family"],
                "run_present": True,
                "source_hash_match": source_hash_match,
                "status": result["status"],
                "model_mode": result["model_mode"],
                "model_id": result["model_id"],
                "scientific_question": result.get("scientific_question"),
                "max_claims": result.get("max_claims"),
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
                "dropped_claim_count": len(run_dropped),
                "cross_metric_replicates": (
                    paper_cross_metric_replicates
                ),
            }
        )

    present = [row for row in papers if row["run_present"]]
    total_claims = sum(
        int(row["extracted_claim_count"]) for row in present
    )
    verified_claims = sum(
        int(row["evidence_verified_claim_count"]) for row in present
    )
    value_kind_recovered = sum(
        int(row["value_kind_evidence_recovered"]) for row in anchors
    )
    full_score_pass = sum(
        int(row["full_anchor_score_pass"]) for row in anchors
    )
    return {
        "stage_id": stage_id,
        "runs_root": str(runs_root.relative_to(ROOT)),
        "expected_paper_count": len(paper_config["papers"]),
        "present_run_count": len(present),
        "all_run_sources_match_frozen_hashes": all(
            row["source_hash_match"] for row in present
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
        "verification_note_counts": dict(
            sorted(verification_note_counts.items())
        ),
        "dropped_claim_count": len(dropped_claims),
        "dropped_claims": dropped_claims,
        "cross_metric_replicate_count": sum(
            cross_metric_replicate_counts.values()
        ),
        "cross_metric_replicate_counts": dict(
            sorted(cross_metric_replicate_counts.items())
        ),
        "anchor_diagnostics": {
            "frozen_anchor_count": len(anchors),
            "candidate_found_count": sum(
                int(row["anchor_candidate_found"]) for row in anchors
            ),
            "value_kind_evidence_recovered_count": (
                value_kind_recovered
            ),
            "full_anchor_score_pass_count": full_score_pass,
            "anchors": anchors,
        },
        "papers": papers,
    }


def build_query_adaptation_audit(
    *,
    adaptation_config_path: Path,
    original_root: Path,
    pre_boundary_fix_root: Path,
    pre_page_relocation_fix_root: Path,
    post_boundary_fix_root: Path,
) -> dict[str, Any]:
    adaptation = read_json(adaptation_config_path)
    paper_config = read_json(ROOT / adaptation["paper_config_path"])
    stages = [
        summarize_run_root(
            stage_id="frozen_external_v1_without_question",
            runs_root=original_root,
            paper_config=paper_config,
        ),
        summarize_run_root(
            stage_id="query_adaptation_pre_boundary_fix",
            runs_root=pre_boundary_fix_root,
            paper_config=paper_config,
        ),
        summarize_run_root(
            stage_id="query_adaptation_post_boundary_pre_relocation",
            runs_root=pre_page_relocation_fix_root,
            paper_config=paper_config,
        ),
        summarize_run_root(
            stage_id="query_adaptation_post_boundary_and_relocation",
            runs_root=post_boundary_fix_root,
            paper_config=paper_config,
        ),
    ]
    final = stages[-1]
    execution_complete = all(
        stage["present_run_count"] == stage["expected_paper_count"]
        for stage in stages
    )
    question_matches = all(
        paper.get("scientific_question")
        == adaptation["scientific_question"]
        for paper in final["papers"]
        if paper["run_present"]
    )
    return {
        "adaptation_id": adaptation["adaptation_id"],
        "role": adaptation["role"],
        "used_for_tuning": True,
        "eligible_for_formal_evaluation": False,
        "formal_performance_claim_allowed": False,
        "scientific_question": adaptation["scientific_question"],
        "max_claims": adaptation["max_claims"],
        "all_adaptation_stages_complete": execution_complete,
        "post_fix_question_matches_frozen_adaptation_config": (
            question_matches
        ),
        "stages": stages,
        "interpretation": (
            "This comparison is an adaptation diagnostic on papers already "
            "seen during external challenge v1. It may show whether a "
            "process-independent question and generic claim-boundary rules "
            "repair target selection, cross-metric replicate misuse, dropped "
            "claims, or quote verification. It is not unseen performance and "
            "must not be reported as a formal accuracy estimate."
        ),
        "claim_boundary": adaptation["claim_boundary"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Audit the seen-paper query-conditioning adaptation without "
            "promoting it to formal external evaluation."
        )
    )
    parser.add_argument(
        "--config",
        default="configs/evidence_readiness_query_adaptation_v1.json",
    )
    parser.add_argument(
        "--original-root",
        default="results/claim_readiness_external_challenge_v1",
    )
    parser.add_argument(
        "--pre-boundary-fix-root",
        default=(
            "results/"
            "claim_readiness_query_adaptation_v1_pre_boundary_fix"
        ),
    )
    parser.add_argument(
        "--pre-page-relocation-fix-root",
        default=(
            "results/"
            "claim_readiness_query_adaptation_v1_pre_page_relocation_fix"
        ),
    )
    parser.add_argument(
        "--post-boundary-fix-root",
        default="results/claim_readiness_query_adaptation_v1",
    )
    parser.add_argument(
        "--output",
        default=(
            "results/claim_readiness_query_adaptation_v1/"
            "query_adaptation_audit.json"
        ),
    )
    args = parser.parse_args()
    audit = build_query_adaptation_audit(
        adaptation_config_path=ROOT / args.config,
        original_root=ROOT / args.original_root,
        pre_boundary_fix_root=ROOT / args.pre_boundary_fix_root,
        pre_page_relocation_fix_root=(
            ROOT / args.pre_page_relocation_fix_root
        ),
        post_boundary_fix_root=ROOT / args.post_boundary_fix_root,
    )
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if audit["all_adaptation_stages_complete"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
