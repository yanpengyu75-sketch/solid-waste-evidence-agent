from __future__ import annotations

import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

from .generic_schema import AgentRunResult, EvidenceSpan
from .ingest import verify_quote


def _normalized(value: Any) -> str:
    return " ".join(
        re.findall(
            r"[a-z0-9]+",
            str(value or "").casefold().replace("−", "-"),
        )
    )


def _reported(status: Any, value: Any) -> bool:
    return str(status) == "reported" and value not in {None, ""}


def _evidence_payload(evidence: EvidenceSpan | None) -> dict[str, Any]:
    if evidence is None:
        return {
            "evidence_page": "",
            "evidence_locator": "",
            "evidence_quote": "",
            "evidence_verified": False,
        }
    return {
        "evidence_page": evidence.page or "",
        "evidence_locator": evidence.locator,
        "evidence_quote": evidence.quote,
        "evidence_verified": bool(evidence.verified),
    }


def flatten_agent_prediction(
    paper: dict[str, Any],
    result: AgentRunResult,
) -> list[dict[str, Any]]:
    extraction = result.extraction
    if extraction is None:
        return []
    rows: list[dict[str, Any]] = []

    def append(
        *,
        scope: str,
        object_name: str,
        role: str,
        field_name: str,
        value: Any,
        unit: Any,
        basis: Any,
        status: str,
        evidence: EvidenceSpan | None,
    ) -> None:
        row = {
            "paper_id": paper["paper_id"],
            "doi": paper.get("doi", ""),
            "process_family": paper.get("process_family", ""),
            "field_scope": scope,
            "object_name": object_name,
            "object_role_or_type": role,
            "field_name": field_name,
            "value": value,
            "unit": unit or "",
            "basis": basis or "",
            "field_status": status,
            "run_status": result.status,
            "selected_archetype": result.selected_archetype,
        }
        row.update(_evidence_payload(evidence))
        rows.append(row)

    for field_name in (
        "title",
        "valorization_route",
        "target_product",
        "functional_unit",
        "allocation_mode",
    ):
        value = getattr(extraction, field_name, None)
        status = (
            str(value)
            if field_name == "allocation_mode"
            and value in {"not_reported", "needs_review"}
            else "reported"
            if value not in {None, ""}
            else "not_reported"
        )
        append(
            scope="paper",
            object_name="paper",
            role="paper",
            field_name=field_name,
            value=value,
            unit="",
            basis="source reported",
            status=status,
            evidence=None,
        )
    waste_names = getattr(extraction, "waste_names", [])
    if waste_names:
        append(
            scope="paper",
            object_name="paper",
            role="paper",
            field_name="waste_names",
            value=" | ".join(waste_names),
            unit="",
            basis="source reported",
            status="reported",
            evidence=None,
        )

    if hasattr(extraction, "flows"):
        for flow in extraction.flows:
            append(
                scope="flow",
                object_name=flow.name,
                role=flow.role,
                field_name="quantity",
                value=flow.quantity.value,
                unit=flow.quantity.unit,
                basis="as reported",
                status=flow.quantity.status,
                evidence=flow.quantity.evidence,
            )
        for operation in extraction.operations:
            append(
                scope="operation",
                object_name=operation.name,
                role=operation.operation_type,
                field_name="presence",
                value=operation.name,
                unit="",
                basis="source reported",
                status="reported",
                evidence=operation.evidence,
            )
            for field_name in (
                "electricity",
                "heat",
                "temperature",
                "duration",
            ):
                quantity = getattr(operation, field_name)
                append(
                    scope="operation",
                    object_name=operation.name,
                    role=operation.operation_type,
                    field_name=field_name,
                    value=quantity.value,
                    unit=quantity.unit,
                    basis="as reported",
                    status=quantity.status,
                    evidence=quantity.evidence,
                )
        for metric in extraction.performance_metrics:
            append(
                scope="performance",
                object_name=metric.name,
                role=metric.direction,
                field_name="quantity",
                value=metric.quantity.value,
                unit=metric.quantity.unit,
                basis="as reported",
                status=metric.quantity.status,
                evidence=metric.quantity.evidence,
            )
    else:
        for datum in extraction.global_fields:
            append(
                scope="paper",
                object_name="paper",
                role="paper",
                field_name=datum.name,
                value=datum.value,
                unit=datum.unit,
                basis=datum.basis,
                status=datum.status,
                evidence=datum.evidence,
            )
        for record in extraction.records:
            for datum in record.fields:
                append(
                    scope="flow",
                    object_name=record.record_id,
                    role="record",
                    field_name=datum.name,
                    value=datum.value,
                    unit=datum.unit,
                    basis=datum.basis,
                    status=datum.status,
                    evidence=datum.evidence,
                )
    return rows


def validate_completed_gold(
    rows: list[dict[str, Any]],
    expected_papers: set[str],
) -> list[str]:
    issues = []
    annotated = [
        row
        for row in rows
        if str(row.get("field_name", "")).strip()
        or str(row.get("field_status", "")).strip()
    ]
    papers = {str(row.get("paper_id", "")) for row in annotated}
    missing_papers = sorted(expected_papers - papers)
    if missing_papers:
        issues.append(f"missing annotated papers: {missing_papers}")
    for row in annotated:
        row_id = row.get("annotation_row_id", "")
        if row.get("field_status") not in {
            "reported",
            "not_reported",
            "needs_review",
        }:
            issues.append(f"{row_id}: invalid or missing field_status")
        if not str(row.get("field_scope", "")).strip():
            issues.append(f"{row_id}: missing field_scope")
        if not str(row.get("field_name", "")).strip():
            issues.append(f"{row_id}: missing field_name")
        if row.get("field_status") == "reported":
            for field in ("value", "evidence_page", "evidence_quote"):
                if not str(row.get(field, "")).strip():
                    issues.append(f"{row_id}: missing {field}")
    return issues


def _field_alias(value: Any) -> str:
    normalized = _normalized(value)
    aliases = {
        "amount": "quantity",
        "mass": "quantity",
        "yield": "quantity",
        "recovery": "quantity",
        "conversion": "quantity",
        "temperature c": "temperature",
        "time": "duration",
        "operation": "presence",
        "reported": "presence",
    }
    return aliases.get(normalized, normalized)


def _candidate_score(gold: dict[str, Any], prediction: dict[str, Any]) -> float:
    if gold["paper_id"] != prediction["paper_id"]:
        return -1.0
    if _normalized(gold["field_scope"]) != _normalized(
        prediction["field_scope"]
    ):
        return -1.0
    if _field_alias(gold["field_name"]) != _field_alias(
        prediction["field_name"]
    ):
        return -1.0
    gold_name = _normalized(gold.get("object_name"))
    pred_name = _normalized(prediction.get("object_name"))
    name_score = (
        1.0
        if gold_name == pred_name
        else SequenceMatcher(None, gold_name, pred_name).ratio()
    )
    gold_role = _normalized(gold.get("object_role_or_type"))
    pred_role = _normalized(prediction.get("object_role_or_type"))
    role_bonus = 0.15 if gold_role and gold_role == pred_role else 0.0
    if gold["field_scope"] == "paper":
        name_score = max(name_score, 0.85)
    return min(1.0, name_score + role_bonus)


def match_generic_fields(
    gold_rows: list[dict[str, Any]],
    prediction_rows: list[dict[str, Any]],
    *,
    minimum_similarity: float = 0.55,
) -> dict[str, Any]:
    candidates = []
    for gold_index, gold in enumerate(gold_rows):
        for pred_index, prediction in enumerate(prediction_rows):
            score = _candidate_score(gold, prediction)
            if score >= minimum_similarity:
                candidates.append((score, gold_index, pred_index))
    matches = []
    used_gold = set()
    used_prediction = set()
    for score, gold_index, pred_index in sorted(
        candidates,
        reverse=True,
    ):
        if gold_index in used_gold or pred_index in used_prediction:
            continue
        used_gold.add(gold_index)
        used_prediction.add(pred_index)
        matches.append(
            {
                "gold_index": gold_index,
                "prediction_index": pred_index,
                "similarity": score,
            }
        )
    return {
        "matches": matches,
        "unmatched_gold_indices": [
            index for index in range(len(gold_rows)) if index not in used_gold
        ],
        "unmatched_prediction_indices": [
            index
            for index in range(len(prediction_rows))
            if index not in used_prediction
        ],
    }


def _unit(value: Any) -> str:
    return (
        str(value or "")
        .casefold()
        .replace(" ", "")
        .replace("·", "")
        .replace("−", "-")
        .replace("³", "3")
    )


def _canonical_numeric(value: Any, unit: Any) -> tuple[float, str] | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    normalized = _unit(unit)
    factors = {
        "kg": (1.0, "kg"),
        "g": (0.001, "kg"),
        "mg": (1e-6, "kg"),
        "t": (1000.0, "kg"),
        "tonne": (1000.0, "kg"),
        "kwh": (1.0, "kWh"),
        "wh": (0.001, "kWh"),
        "mj": (1 / 3.6, "kWh"),
        "kj": (1 / 3600, "kWh"),
        "h": (1.0, "h"),
        "hr": (1.0, "h"),
        "min": (1 / 60, "h"),
        "s": (1 / 3600, "h"),
        "day": (24.0, "h"),
        "days": (24.0, "h"),
        "%": (1.0, "%"),
        "wt%": (1.0, "%"),
        "mol%": (1.0, "%"),
        "c": (1.0, "degC"),
        "°c": (1.0, "degC"),
    }
    if normalized in factors:
        factor, canonical_unit = factors[normalized]
        return number * factor, canonical_unit
    if normalized in {"k", "kelvin"}:
        return number - 273.15, "degC"
    if normalized in {"", "-", "ratio", "dimensionless"}:
        return number, "dimensionless"
    return number, normalized


def _value_comparison(
    gold: dict[str, Any],
    prediction: dict[str, Any],
) -> tuple[bool, bool, float | None, float | None]:
    gold_numeric = _canonical_numeric(gold.get("value"), gold.get("unit"))
    pred_numeric = _canonical_numeric(
        prediction.get("value"),
        prediction.get("unit"),
    )
    if gold_numeric is not None and pred_numeric is not None:
        if gold_numeric[1] != pred_numeric[1]:
            return False, False, None, None
        error = abs(pred_numeric[0] - gold_numeric[0])
        relative = (
            error / abs(gold_numeric[0])
            if gold_numeric[0] != 0
            else None
        )
        tolerance = max(1e-6, abs(gold_numeric[0]) * 1e-4)
        return error <= tolerance, True, error, relative
    return (
        _normalized(gold.get("value"))
        == _normalized(prediction.get("value")),
        _unit(gold.get("unit")) == _unit(prediction.get("unit")),
        None,
        None,
    )


def _quote_overlap(gold_quote: Any, prediction_quote: Any) -> bool:
    gold_tokens = set(_normalized(gold_quote).split())
    prediction_tokens = set(_normalized(prediction_quote).split())
    union = gold_tokens | prediction_tokens
    if not union:
        return False
    return len(gold_tokens & prediction_tokens) / len(union) >= 0.5


def score_generic_fields(
    gold_rows: list[dict[str, Any]],
    prediction_rows: list[dict[str, Any]],
    documents: dict[str, Any],
    *,
    unresolved_conflict_papers: set[str] | None = None,
) -> dict[str, Any]:
    unresolved_conflict_papers = unresolved_conflict_papers or set()
    gold_rows = [
        row
        for row in gold_rows
        if str(row.get("field_name", "")).strip()
    ]
    matching = match_generic_fields(gold_rows, prediction_rows)
    tp = fp = fn = 0
    numeric_errors = []
    relative_errors = []
    judgements = []
    for match in matching["matches"]:
        gold = gold_rows[match["gold_index"]]
        prediction = prediction_rows[match["prediction_index"]]
        gold_reported = _reported(
            gold.get("field_status"),
            gold.get("value"),
        )
        predicted_reported = _reported(
            prediction.get("field_status"),
            prediction.get("value"),
        )
        value_correct, unit_valid, error, relative = _value_comparison(
            gold,
            prediction,
        )
        document = documents.get(gold["paper_id"])
        gold_evidence = EvidenceSpan(
            page=int(gold["evidence_page"])
            if str(gold.get("evidence_page", "")).strip()
            else None,
            locator=str(gold.get("evidence_locator", "")),
            table_or_figure=None,
            quote=str(gold.get("evidence_quote", "")),
            evidence_type="text",
        )
        gold_verified = (
            verify_quote(
                document,
                page=gold_evidence.page,
                quote=gold_evidence.quote,
            )[0]
            if document is not None and gold_evidence.quote
            else False
        )
        prediction_verified = bool(prediction.get("evidence_verified"))
        evidence_correct = (
            gold_verified
            and prediction_verified
            and _quote_overlap(
                gold.get("evidence_quote"),
                prediction.get("evidence_quote"),
            )
        )
        if gold_reported and predicted_reported and value_correct:
            tp += 1
        elif predicted_reported and (not gold_reported or not value_correct):
            fp += 1
        elif gold_reported:
            fn += 1
        if error is not None:
            numeric_errors.append(error)
        if relative is not None:
            relative_errors.append(relative)
        judgements.append(
            {
                "paper_id": gold["paper_id"],
                "process_family": gold.get("process_family", ""),
                "field_id": gold.get("annotation_row_id", ""),
                "field_scope": gold.get("field_scope", ""),
                "object_name": gold.get("object_name", ""),
                "field_name": gold.get("field_name", ""),
                "match_similarity": match["similarity"],
                "gold_reported": gold_reported,
                "predicted_reported": predicted_reported,
                "evidence_verified": prediction_verified,
                "unit_valid": unit_valid,
                "conflict_free": (
                    gold["paper_id"] not in unresolved_conflict_papers
                ),
                "value_correct": value_correct,
                "gold_quote_verified": gold_verified,
                "evidence_correct": evidence_correct,
            }
        )
    for index in matching["unmatched_gold_indices"]:
        gold = gold_rows[index]
        gold_reported = _reported(
            gold.get("field_status"),
            gold.get("value"),
        )
        if gold_reported:
            fn += 1
        judgements.append(
            {
                "paper_id": gold["paper_id"],
                "process_family": gold.get("process_family", ""),
                "field_id": gold.get("annotation_row_id", ""),
                "field_scope": gold.get("field_scope", ""),
                "object_name": gold.get("object_name", ""),
                "field_name": gold.get("field_name", ""),
                "match_similarity": None,
                "gold_reported": gold_reported,
                "predicted_reported": False,
                "evidence_verified": False,
                "unit_valid": False,
                "conflict_free": (
                    gold["paper_id"] not in unresolved_conflict_papers
                ),
                "value_correct": False,
                "gold_quote_verified": False,
                "evidence_correct": False,
            }
        )
    for index in matching["unmatched_prediction_indices"]:
        prediction = prediction_rows[index]
        if _reported(
            prediction.get("field_status"),
            prediction.get("value"),
        ):
            fp += 1
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None
        and recall is not None
        and precision + recall
        else None
    )
    return {
        "metrics": {
            "true_positive_fields": tp,
            "false_positive_fields": fp,
            "false_negative_fields": fn,
            "field_precision": precision,
            "field_recall": recall,
            "field_f1": f1,
            "matched_fields": len(matching["matches"]),
            "unmatched_gold_fields": len(
                matching["unmatched_gold_indices"]
            ),
            "unmatched_prediction_fields": len(
                matching["unmatched_prediction_indices"]
            ),
            "numeric_mae_canonical_units": (
                sum(numeric_errors) / len(numeric_errors)
                if numeric_errors
                else None
            ),
            "numeric_mape": (
                sum(relative_errors) / len(relative_errors)
                if relative_errors
                else None
            ),
        },
        "field_judgements": judgements,
    }
