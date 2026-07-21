from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata
from typing import Any

from solid_waste_lci_agent.claim_validation import (
    score_outcome_against_anchor,
)
from solid_waste_lci_agent.evidence_readiness import (
    ClaimReadinessInput,
    ReportedOutcome,
)


ROOT = Path(__file__).resolve().parents[1]
OUTCOME_KINDS = (
    "scalar",
    "range",
    "replicates",
    "curve",
    "ranking",
    "optimum",
)


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _normalise_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = value.replace("\u00ad", "")
    value = re.sub(r"[‐‑‒–—−]", "-", value)
    value = re.sub(r"\s+", " ", value)
    return value.strip()


def _numeric_values(outcome: ReportedOutcome) -> list[float] | None:
    values: list[float] = []
    for value in outcome.values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        number = float(value)
        if not math.isfinite(number):
            return None
        values.append(number)
    return values


def _same_scalar_or_sequence_values(
    prediction: ReportedOutcome,
    reference: ReportedOutcome,
    *,
    tolerance: float = 1e-6,
) -> bool:
    predicted = _numeric_values(prediction)
    expected = _numeric_values(reference)
    if predicted is None or expected is None or len(predicted) != len(expected):
        return False
    return all(
        abs(left - right) <= tolerance
        for left, right in zip(sorted(predicted), sorted(expected), strict=True)
    )


def _same_curve_values(
    prediction: ReportedOutcome,
    reference: ReportedOutcome,
    *,
    tolerance: float = 1e-6,
) -> bool:
    def points(outcome: ReportedOutcome) -> list[tuple[float, float]] | None:
        parsed: list[tuple[float, float]] = []
        for item in outcome.values:
            if not isinstance(item, dict):
                return None
            x = item.get("x")
            y = item.get("y")
            if (
                isinstance(x, bool)
                or isinstance(y, bool)
                or not isinstance(x, (int, float))
                or not isinstance(y, (int, float))
            ):
                return None
            parsed.append((float(x), float(y)))
        return sorted(parsed) if len(parsed) >= 2 else None

    predicted = points(prediction)
    expected = points(reference)
    if predicted is None or expected is None or len(predicted) != len(expected):
        return False
    return all(
        abs(left_x - right_x) <= tolerance
        and abs(left_y - right_y) <= tolerance
        for (left_x, left_y), (right_x, right_y) in zip(
            predicted,
            expected,
            strict=True,
        )
    )


def _same_optimum_values(
    prediction: ReportedOutcome,
    reference: ReportedOutcome,
    *,
    tolerance: float = 1e-6,
) -> bool:
    def items(outcome: ReportedOutcome) -> dict[str, dict[str, Any]] | None:
        parsed: dict[str, dict[str, Any]] = {}
        for item in outcome.values:
            if not isinstance(item, dict) or item.get("name") is None:
                return None
            name = _normalise_text(str(item["name"]))
            if not name or name in parsed:
                return None
            parsed[name] = item
        return parsed or None

    predicted = items(prediction)
    expected = items(reference)
    if predicted is None or expected is None:
        return False
    if set(predicted) != set(expected):
        return False
    for name in expected:
        left = predicted[name]
        right = expected[name]
        if _normalise_text(str(left.get("unit") or "")) != _normalise_text(
            str(right.get("unit") or "")
        ):
            return False
        left_value = left.get("value")
        right_value = right.get("value")
        if (
            isinstance(left_value, (int, float))
            and not isinstance(left_value, bool)
            and isinstance(right_value, (int, float))
            and not isinstance(right_value, bool)
        ):
            if abs(float(left_value) - float(right_value)) > tolerance:
                return False
        elif _normalise_text(str(left_value)) != _normalise_text(
            str(right_value)
        ):
            return False
    return True


def _same_outcome_values(
    prediction: ReportedOutcome,
    reference: ReportedOutcome,
) -> bool:
    if prediction.kind != reference.kind:
        return False
    if reference.kind in {"scalar", "range", "replicates"}:
        numeric_match = _same_scalar_or_sequence_values(
            prediction,
            reference,
        )
        if numeric_match:
            return True
        return sorted(
            _normalise_text(str(value)) for value in prediction.values
        ) == sorted(
            _normalise_text(str(value)) for value in reference.values
        )
    if reference.kind == "curve":
        return _same_curve_values(prediction, reference)
    if reference.kind == "ranking":
        return [
            _normalise_text(str(value)) for value in prediction.values
        ] == [
            _normalise_text(str(value)) for value in reference.values
        ]
    return _same_optimum_values(prediction, reference)


def _claim_search_text(claim: ClaimReadinessInput) -> str:
    parts = [
        claim.claim_text.value or "",
        claim.claim_text.evidence.quote,
    ]
    if claim.reported_outcome is not None:
        parts.append(claim.reported_outcome.evidence.quote)
    return _normalise_text(" ".join(parts))


def select_anchor_candidate(
    claims: list[ClaimReadinessInput],
    anchor_keywords: list[str],
    reference: ReportedOutcome,
) -> tuple[ClaimReadinessInput | None, dict[str, Any]]:
    """Select a development diagnostic candidate without using paper-specific rules.

    A candidate is considered found only when it contains an exact frozen
    keyword phrase or reproduces the frozen numeric outcome. A kind match alone
    is deliberately insufficient.
    """

    rows: list[tuple[float, ClaimReadinessInput, dict[str, Any]]] = []
    normalised_keywords = [
        _normalise_text(keyword)
        for keyword in anchor_keywords
        if keyword.strip()
    ]
    for claim in claims:
        outcome = claim.reported_outcome
        if outcome is None:
            continue
        search_text = _claim_search_text(claim)
        keyword_hits = [
            keyword
            for keyword in normalised_keywords
            if keyword and keyword in search_text
        ]
        values_match = _same_outcome_values(outcome, reference)
        kind_match = outcome.kind == reference.kind
        score = (
            10.0 * int(values_match)
            + 3.0 * len(keyword_hits)
            + 1.0 * int(kind_match)
            + 0.5 * int(outcome.evidence.verified)
        )
        rows.append(
            (
                score,
                claim,
                {
                    "claim_id": claim.claim_id,
                    "score": score,
                    "values_match": values_match,
                    "kind_match": kind_match,
                    "keyword_hits": keyword_hits,
                    "outcome_evidence_verified": outcome.evidence.verified,
                },
            )
        )
    rows.sort(key=lambda item: (-item[0], item[1].claim_id))
    if not rows:
        return None, {"reason": "no_reported_outcome"}
    _, best_claim, diagnostics = rows[0]
    if not diagnostics["values_match"] and not diagnostics["keyword_hits"]:
        return None, {
            "reason": "no_exact_frozen_keyword_or_numeric_outcome_match",
            "best_nonmatching_candidate": diagnostics,
        }
    return best_claim, diagnostics


def _load_claims(path: Path) -> list[ClaimReadinessInput]:
    payload = read_json(path)
    return [
        ClaimReadinessInput.model_validate(item)
        for item in payload["claims"]
    ]


def _classify_review_item(item: str) -> str:
    lowered = item.casefold()
    if "unverified quote" in lowered:
        return "unverified_quote"
    if "conflict" in lowered:
        return "source_conflict"
    return "other_review_item"


def build_development_audit(
    pilot_config: Path,
    runs_root: Path,
    *,
    previous_runs_root: Path | None = None,
) -> dict[str, Any]:
    pilot = read_json(pilot_config)
    status_counts: Counter[str] = Counter()
    readiness_counts: Counter[str] = Counter()
    review_failure_modes: Counter[str] = Counter()
    outcome_kind_counts: Counter[str] = Counter()
    structurally_valid_kind_counts: Counter[str] = Counter()
    paper_rows: list[dict[str, Any]] = []
    anchor_rows: list[dict[str, Any]] = []
    source_hash_matches: list[bool] = []

    previous_verified_claims = 0
    previous_run_count = 0
    if previous_runs_root is not None and previous_runs_root.exists():
        for result_path in sorted(
            previous_runs_root.glob("*/claim_run_result.json")
        ):
            previous = read_json(result_path)
            previous_run_count += 1
            previous_verified_claims += int(
                previous["evidence_verified_claim_count"]
            )

    for paper in pilot["papers"]:
        paper_id = paper["paper_id"]
        run_dir = runs_root / paper_id
        result_path = run_dir / "claim_run_result.json"
        claims_path = run_dir / "claim_extraction.json"
        source_path = ROOT / paper["source_path"]
        source_hash_match = (
            source_path.exists()
            and sha256_file(source_path) == paper["source_sha256"]
        )
        source_hash_matches.append(source_hash_match)
        if not result_path.exists() or not claims_path.exists():
            paper_rows.append(
                {
                    "paper_id": paper_id,
                    "doi": paper["doi"],
                    "run_present": False,
                    "source_hash_match": source_hash_match,
                }
            )
            continue

        result = read_json(result_path)
        claims = _load_claims(claims_path)
        status_counts[result["status"]] += 1
        readiness_counts.update(result["readiness_counts"])
        for item in result["review_items"]:
            review_failure_modes[_classify_review_item(item)] += 1
        for claim in claims:
            if claim.reported_outcome is None:
                continue
            kind = claim.reported_outcome.kind
            outcome_kind_counts[kind] += 1
            structurally_valid_kind_counts[kind] += 1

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
            anchor_row = {
                "paper_id": paper_id,
                "anchor_id": anchor_payload["anchor_id"],
                "reference_kind": reference.kind,
                "anchor_candidate_found": False,
                "matching": matching,
                "value_kind_evidence_recovered": False,
                "anchor_outcome_comparable": False,
                "anchor_within_tolerance": None,
                "full_anchor_score_pass": False,
                "score": None,
            }
        else:
            score = score_outcome_against_anchor(
                candidate.reported_outcome,
                reference,
            )
            value_kind_evidence_recovered = bool(
                matching["values_match"]
                and matching["kind_match"]
                and candidate.reported_outcome.evidence.verified
            )
            anchor_row = {
                "paper_id": paper_id,
                "anchor_id": anchor_payload["anchor_id"],
                "reference_kind": reference.kind,
                "anchor_candidate_found": True,
                "candidate_claim_id": candidate.claim_id,
                "matching": matching,
                "value_kind_evidence_recovered": (
                    value_kind_evidence_recovered
                ),
                "anchor_outcome_comparable": score.comparable,
                "anchor_within_tolerance": score.within_tolerance,
                "full_anchor_score_pass": bool(
                    score.comparable and score.within_tolerance
                ),
                "score": score.model_dump(mode="json"),
            }
        anchor_rows.append(anchor_row)
        paper_rows.append(
            {
                "paper_id": paper_id,
                "doi": paper["doi"],
                "run_present": True,
                "source_hash_match": source_hash_match,
                "status": result["status"],
                "model_mode": result["model_mode"],
                "model_id": result["model_id"],
                "extracted_claim_count": result["extracted_claim_count"],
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

    present_rows = [row for row in paper_rows if row["run_present"]]
    total_claims = sum(
        int(row["extracted_claim_count"]) for row in present_rows
    )
    verified_claims = sum(
        int(row["evidence_verified_claim_count"]) for row in present_rows
    )
    anchor_found = sum(
        int(row["anchor_candidate_found"]) for row in anchor_rows
    )
    anchor_comparable = sum(
        int(row["anchor_outcome_comparable"]) for row in anchor_rows
    )
    value_kind_evidence_recovered = sum(
        int(row["value_kind_evidence_recovered"]) for row in anchor_rows
    )
    full_anchor_score_pass = sum(
        int(row["full_anchor_score_pass"]) for row in anchor_rows
    )
    representation = {
        kind: {
            "observed_claim_count": outcome_kind_counts[kind],
            "structurally_valid_claim_count": (
                structurally_valid_kind_counts[kind]
            ),
            "frozen_anchor_count": sum(
                row["reference_kind"] == kind for row in anchor_rows
            ),
            "frozen_anchor_recovered_count": sum(
                row["reference_kind"] == kind
                and row["value_kind_evidence_recovered"]
                for row in anchor_rows
            ),
            "correctness_interpretation": (
                "development_anchor_diagnostic_only"
                if any(row["reference_kind"] == kind for row in anchor_rows)
                else "not_evaluated_without_frozen_anchor"
            ),
        }
        for kind in OUTCOME_KINDS
    }
    return {
        "pilot_id": pilot["pilot_id"],
        "role": pilot["role"],
        "used_for_tuning": pilot["used_for_tuning"],
        "eligible_for_formal_evaluation": pilot[
            "eligible_for_formal_evaluation"
        ],
        "formal_performance_claim_allowed": False,
        "expected_development_papers": len(pilot["papers"]),
        "present_run_count": len(present_rows),
        "all_expected_runs_present": (
            len(present_rows) == len(pilot["papers"])
        ),
        "all_source_hashes_match": bool(source_hash_matches)
        and all(source_hash_matches),
        "status_counts": dict(sorted(status_counts.items())),
        "total_extracted_claim_count": total_claims,
        "evidence_verified_claim_count": verified_claims,
        "outcome_evidence_verified_fraction": (
            verified_claims / total_claims if total_claims else None
        ),
        "readiness_counts": dict(sorted(readiness_counts.items())),
        "accepted_reconstruction_count": sum(
            int(row["accepted_reconstruction_count"])
            for row in present_rows
        ),
        "decision_stress_test_ready_count": sum(
            int(row["decision_stress_test_ready_count"])
            for row in present_rows
        ),
        "review_failure_mode_counts": dict(
            sorted(review_failure_modes.items())
        ),
        "outcome_representation": representation,
        "anchor_diagnostics": {
            "frozen_anchor_count": len(anchor_rows),
            "candidate_found_count": anchor_found,
            "value_kind_evidence_recovered_count": (
                value_kind_evidence_recovered
            ),
            "comparable_count": anchor_comparable,
            "full_anchor_score_pass_count": full_anchor_score_pass,
            "value_kind_evidence_recovery_fraction": (
                value_kind_evidence_recovered / len(anchor_rows)
                if anchor_rows
                else None
            ),
            "full_anchor_score_pass_fraction": (
                full_anchor_score_pass / len(anchor_rows)
                if anchor_rows
                else None
            ),
            "anchors": anchor_rows,
        },
        "pre_generic_fix_comparison": {
            "available": previous_run_count > 0,
            "previous_run_count": previous_run_count,
            "previous_evidence_verified_claim_count": (
                previous_verified_claims
            ),
            "current_evidence_verified_claim_count": verified_claims,
            "descriptive_delta": (
                verified_claims - previous_verified_claims
                if previous_run_count
                else None
            ),
            "interpretation": (
                "Descriptive development rerun comparison only; model "
                "sampling and code changes prevent a formal paired claim."
            ),
        },
        "papers": paper_rows,
        "claim_boundary": (
            "All papers and anchors in this audit are development artifacts "
            "used for tuning. Structural validity and frozen-anchor recovery "
            "are diagnostics only and do not establish unseen transfer, "
            "formal extraction accuracy, or general solid-waste coverage."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Audit common quantitative-claim Agent development runs against "
            "frozen development-only anchors."
        )
    )
    parser.add_argument(
        "--pilot-config",
        default="configs/evidence_readiness_development_pilot_v1.json",
    )
    parser.add_argument(
        "--runs-root",
        default="results/claim_readiness_development_v1",
    )
    parser.add_argument(
        "--previous-runs-root",
        default="results/claim_readiness_development_v1_pre_generic_fix",
    )
    parser.add_argument(
        "--output",
        default=(
            "results/claim_readiness_development_v1/"
            "development_audit.json"
        ),
    )
    args = parser.parse_args()

    previous = Path(args.previous_runs_root)
    audit = build_development_audit(
        ROOT / args.pilot_config,
        ROOT / args.runs_root,
        previous_runs_root=(
            ROOT / previous if not previous.is_absolute() else previous
        ),
    )
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if audit["all_expected_runs_present"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
