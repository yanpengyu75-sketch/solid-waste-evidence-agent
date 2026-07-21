from __future__ import annotations

import hashlib
from collections import defaultdict
from typing import Any, Iterable


HUMAN_REFERENCE_FIELDS = [
    "paper_id",
    "doi",
    "title",
    "waste_class",
    "source_path",
    "reference_decision",
    "primary_exclusion_reason",
    "mixture_evidence_locator",
    "strength_28d_evidence_locator",
    "decision_evidence_quote",
    "annotator_id",
    "annotation_date",
    "notes",
]

VALID_REFERENCE_DECISIONS = {"include", "exclude", "uncertain"}
VALID_SCREENING_DECISIONS = {
    "include_candidate",
    "exclude_candidate",
    "needs_review",
}


TITLE_RISK_TERMS = {
    "review",
    "future directions",
    "machine learning",
    "relationship between",
    "backfill",
    "soil stabilization",
    "durability and environmental impact",
}


def title_risk(title: str) -> bool:
    lower = title.casefold()
    return any(term in lower for term in TITLE_RISK_TERMS)


def _rank(row: dict[str, Any], seed: int) -> str:
    return hashlib.sha256(
        f"{seed}|{row['paper_id']}".encode("utf-8")
    ).hexdigest()


def select_screening_validation_rows(
    rows: Iterable[dict[str, Any]],
    *,
    target: int,
    seed: int,
    risk_target: int = 5,
) -> list[dict[str, Any]]:
    candidates = [dict(row) for row in rows]
    risks = sorted(
        (row for row in candidates if title_risk(str(row.get("title", "")))),
        key=lambda row: _rank(row, seed),
    )[:risk_target]
    selected_ids = {row["paper_id"] for row in risks}
    by_class: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in candidates:
        if row["paper_id"] in selected_ids:
            continue
        by_class[str(row.get("waste_class") or "other")].append(row)
    for group in by_class.values():
        group.sort(key=lambda row: _rank(row, seed))

    selected = list(risks)
    index = 0
    while len(selected) < target:
        added = False
        for waste_class in sorted(by_class):
            group = by_class[waste_class]
            if index < len(group):
                selected.append(group[index])
                added = True
                if len(selected) == target:
                    break
        if not added:
            break
        index += 1
    return sorted(selected, key=lambda row: row["paper_id"])


def build_human_reference_rows(
    manifest_rows: Iterable[dict[str, Any]],
) -> list[dict[str, str]]:
    rows = []
    for row in manifest_rows:
        rows.append(
            {
                "paper_id": str(row["paper_id"]),
                "doi": str(row.get("doi", "")),
                "title": str(row.get("title", "")),
                "waste_class": str(row.get("waste_class", "")),
                "source_path": str(row.get("source_path", "")),
                "reference_decision": "",
                "primary_exclusion_reason": "",
                "mixture_evidence_locator": "",
                "strength_28d_evidence_locator": "",
                "decision_evidence_quote": "",
                "annotator_id": "",
                "annotation_date": "",
                "notes": "",
            }
        )
    return rows


def score_screening_predictions(
    prediction_rows: Iterable[dict[str, Any]],
    reference_rows: Iterable[dict[str, Any]],
) -> dict[str, Any]:
    predictions = {
        str(row["paper_id"]): str(row["screening_decision"])
        for row in prediction_rows
    }
    references = {
        str(row["paper_id"]): str(row.get("reference_decision", "")).strip()
        for row in reference_rows
    }
    if set(predictions) != set(references):
        raise ValueError("prediction and reference paper IDs differ")
    invalid_predictions = sorted(
        {
            value
            for value in predictions.values()
            if value not in VALID_SCREENING_DECISIONS
        }
    )
    if invalid_predictions:
        raise ValueError(
            f"invalid screening decisions: {invalid_predictions}"
        )
    missing = sorted(
        paper_id for paper_id, value in references.items() if not value
    )
    invalid_references = sorted(
        {
            value
            for value in references.values()
            if value and value not in VALID_REFERENCE_DECISIONS
        }
    )
    if invalid_references:
        raise ValueError(
            f"invalid reference decisions: {invalid_references}"
        )
    if missing:
        return {
            "status": "blocked_pending_human_reference",
            "papers": len(predictions),
            "annotated": len(predictions) - len(missing),
            "missing_reference_paper_ids": missing,
        }

    matrix = {
        reference: {prediction: 0 for prediction in sorted(
            VALID_SCREENING_DECISIONS
        )}
        for reference in sorted(VALID_REFERENCE_DECISIONS)
    }
    for paper_id, reference in references.items():
        matrix[reference][predictions[paper_id]] += 1

    decisive_ids = [
        paper_id
        for paper_id, reference in references.items()
        if reference in {"include", "exclude"}
    ]
    automated_ids = [
        paper_id
        for paper_id in decisive_ids
        if predictions[paper_id] != "needs_review"
    ]
    tp = sum(
        references[paper_id] == "include"
        and predictions[paper_id] == "include_candidate"
        for paper_id in decisive_ids
    )
    fp = sum(
        references[paper_id] == "exclude"
        and predictions[paper_id] == "include_candidate"
        for paper_id in decisive_ids
    )
    tn = sum(
        references[paper_id] == "exclude"
        and predictions[paper_id] == "exclude_candidate"
        for paper_id in decisive_ids
    )
    fn = sum(
        references[paper_id] == "include"
        and predictions[paper_id] != "include_candidate"
        for paper_id in decisive_ids
    )
    resolved_correct = sum(
        (
            references[paper_id] == "include"
            and predictions[paper_id] == "include_candidate"
        )
        or (
            references[paper_id] == "exclude"
            and predictions[paper_id] == "exclude_candidate"
        )
        for paper_id in automated_ids
    )

    def ratio(numerator: int, denominator: int) -> float | None:
        return numerator / denominator if denominator else None

    precision = ratio(tp, tp + fp)
    recall = ratio(tp, tp + fn)
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None
        and recall is not None
        and precision + recall
        else None
    )
    return {
        "status": "complete",
        "papers": len(predictions),
        "decisive_reference_papers": len(decisive_ids),
        "uncertain_reference_papers": len(predictions) - len(decisive_ids),
        "confusion_matrix": matrix,
        "automation_coverage": ratio(len(automated_ids), len(decisive_ids)),
        "needs_review_rate": ratio(
            sum(
                prediction == "needs_review"
                for prediction in predictions.values()
            ),
            len(predictions),
        ),
        "include_precision": precision,
        "include_recall": recall,
        "include_f1": f1,
        "exclude_specificity": ratio(tn, tn + fp),
        "resolved_accuracy": ratio(
            resolved_correct,
            len(automated_ids),
        ),
        "counts": {"tp": tp, "fp": fp, "tn": tn, "fn": fn},
    }
