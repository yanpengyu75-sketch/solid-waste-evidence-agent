from __future__ import annotations

import re
from collections import Counter
from typing import Any

import numpy as np
from scipy.optimize import linear_sum_assignment

from .cementitious_schema import CementitiousPaperExtraction
from .generic_schema import DocumentArtifact, EvidenceSpan
from .ingest import verify_quote


def _unit(value: str | None) -> str:
    return (
        str(value or "")
        .casefold()
        .replace(" ", "")
        .replace("·", "")
        .replace("−", "-")
        .replace("⁻", "-")
        .replace("³", "3")
        .replace("²", "2")
    )


def _value(item: Any) -> Any:
    if item is None:
        return None
    if hasattr(item, "value"):
        return item.value
    return getattr(item, "amount", None)


def _status(item: Any) -> str:
    return str(getattr(item, "status", "not_reported"))


def _reported(item: Any) -> bool:
    return (
        item is not None
        and _status(item) == "reported"
        and _value(item) is not None
    )


def _canonical_numeric(
    target_key: str,
    item: Any,
) -> tuple[float, str] | None:
    value = _value(item)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None
    value = float(value)
    unit = _unit(getattr(item, "unit", None))
    if target_key.startswith("component:"):
        factors = {
            "kg/m3": 1.0,
            "kgm-3": 1.0,
            "kgm3": 1.0,
            "g/l": 1.0,
            "gl-1": 1.0,
            "g/m3": 0.001,
            "gm-3": 0.001,
            "t/m3": 1000.0,
            "tm-3": 1000.0,
        }
        if unit in factors:
            return value * factors[unit], "kg/m3"
        if unit in {"%", "pct", "percent", "wt%", "mass%"}:
            return value, "%"
        return None
    if target_key.startswith("strength_age:"):
        factors = {
            "day": 1.0,
            "days": 1.0,
            "d": 1.0,
            "h": 1 / 24,
            "hr": 1 / 24,
            "hours": 1 / 24,
            "week": 7.0,
            "weeks": 7.0,
        }
        return (
            (value * factors[unit], "day")
            if unit in factors
            else None
        )
    if target_key.startswith("strength:"):
        factors = {
            "mpa": 1.0,
            "n/mm2": 1.0,
            "nmm-2": 1.0,
            "kpa": 0.001,
            "pa": 1e-6,
            "gpa": 1000.0,
        }
        return (
            (value * factors[unit], "MPa")
            if unit in factors
            else None
        )
    field_name = target_key.split(":", 1)[-1]
    if field_name in {
        "water_binder_ratio",
        "liquid_binder_ratio",
        "activator_modulus",
    }:
        if unit in {"", "-", "ratio", "dimensionless"}:
            return value, "ratio"
        if unit in {"%", "pct", "percent"}:
            return value / 100.0, "ratio"
        return None
    if field_name == "activator_concentration_mol_l":
        if unit in {"mol/l", "moll-1", "m"}:
            return value, "mol/L"
        return None
    if field_name == "relative_humidity_pct":
        if unit in {"%", "pct", "percent"}:
            return value, "%"
        return None
    if field_name == "curing_temperature_c":
        if unit in {"c", "°c", "degc"}:
            return value, "degC"
        if unit in {"k", "kelvin"}:
            return value - 273.15, "degC"
        if unit in {"f", "°f", "degf"}:
            return (value - 32) * 5 / 9, "degC"
        return None
    return value, unit


def _record_targets(record: Any) -> dict[str, Any]:
    targets: dict[str, Any] = {
        f"field:{field.name}": field for field in record.fields
    }
    component_counts = Counter(
        component.canonical_name for component in record.components
    )
    seen: Counter[str] = Counter()
    for component in record.components:
        seen[component.canonical_name] += 1
        suffix = (
            f"#{seen[component.canonical_name]}"
            if component_counts[component.canonical_name] > 1
            else ""
        )
        targets[
            f"component:{component.canonical_name}{suffix}"
        ] = component
    for index, observation in enumerate(record.strength_observations):
        canonical_age = _canonical_numeric(
            "strength_age:observation",
            observation.age_days,
        )
        if canonical_age is not None:
            age_value, age_unit = canonical_age
            age_key = f"{age_unit}={age_value:g}"
        else:
            raw_age = _value(observation.age_days)
            age_key = (
                f"raw={raw_age}:{_unit(observation.age_days.unit)}"
                if raw_age is not None
                else f"unknown{index}"
            )
        targets[
            f"strength:{age_key}"
        ] = observation.compressive_strength_mpa
        targets[f"strength_age:{age_key}"] = observation.age_days
    return targets


def _record_signature(record: Any) -> dict[str, float]:
    signature = {}
    for key, item in _record_targets(record).items():
        if not (
            key.startswith("component:")
            or key in {
                "field:water_binder_ratio",
                "field:liquid_binder_ratio",
                "field:activator_modulus",
                "field:activator_concentration_mol_l",
                "field:curing_temperature_c",
            }
        ):
            continue
        canonical = _canonical_numeric(key, item)
        if canonical is not None and _status(item) in {
            "reported",
            "needs_review",
        }:
            signature[key] = canonical[0]
    return signature


def _record_similarity(prediction: Any, gold: Any) -> float:
    pred = _record_signature(prediction)
    ref = _record_signature(gold)
    score = 0.15 if prediction.record_id == gold.record_id else 0.0
    if pred or ref:
        pred_keys = set(pred)
        ref_keys = set(ref)
        shared = pred_keys & ref_keys
        union = pred_keys | ref_keys
        score += 0.35 * (len(shared) / len(union))
        if shared:
            similarities = []
            for key in shared:
                denominator = max(abs(ref[key]), 1.0)
                similarities.append(
                    max(0.0, 1.0 - abs(pred[key] - ref[key]) / denominator)
                )
            score += 0.5 * (sum(similarities) / len(similarities))
    elif prediction.record_id == gold.record_id:
        score = 0.5
    return min(score, 1.0)


def match_records(
    prediction: CementitiousPaperExtraction,
    gold: CementitiousPaperExtraction,
    *,
    minimum_similarity: float = 0.25,
) -> dict[str, Any]:
    pred_records = prediction.records
    gold_records = gold.records
    if not pred_records or not gold_records:
        return {
            "pairs": [],
            "unmatched_prediction_indices": list(range(len(pred_records))),
            "unmatched_gold_indices": list(range(len(gold_records))),
        }
    similarity = np.array(
        [
            [_record_similarity(pred, ref) for ref in gold_records]
            for pred in pred_records
        ],
        dtype=float,
    )
    pred_indices, gold_indices = linear_sum_assignment(1.0 - similarity)
    pairs = []
    used_pred = set()
    used_gold = set()
    for pred_index, gold_index in zip(
        pred_indices, gold_indices, strict=True
    ):
        value = float(similarity[pred_index, gold_index])
        if value < minimum_similarity:
            continue
        used_pred.add(int(pred_index))
        used_gold.add(int(gold_index))
        pairs.append(
            {
                "prediction_index": int(pred_index),
                "gold_index": int(gold_index),
                "prediction_record_id": pred_records[pred_index].record_id,
                "gold_record_id": gold_records[gold_index].record_id,
                "similarity": value,
                "record_id_equal": (
                    pred_records[pred_index].record_id
                    == gold_records[gold_index].record_id
                ),
            }
        )
    return {
        "pairs": pairs,
        "unmatched_prediction_indices": [
            index for index in range(len(pred_records)) if index not in used_pred
        ],
        "unmatched_gold_indices": [
            index for index in range(len(gold_records)) if index not in used_gold
        ],
    }


def _normalize_quote(value: str) -> str:
    return " ".join(
        re.findall(r"[a-z0-9.%-]+", value.casefold().replace("−", "-"))
    )


def _quote_tokens(value: str) -> set[str]:
    return set(_normalize_quote(value).split())


def _verify_evidence(
    document: DocumentArtifact | None,
    evidence: EvidenceSpan,
) -> bool | None:
    if document is None:
        return None
    verified, _ = verify_quote(
        document,
        page=evidence.page,
        quote=evidence.quote,
    )
    return verified


def _evidence_span_agreement(
    prediction: Any,
    gold: Any,
    *,
    prediction_verified: bool | None,
    gold_verified: bool | None,
) -> tuple[bool | None, bool | None]:
    if prediction_verified is None or gold_verified is None:
        return None, None
    if not prediction_verified or not gold_verified:
        return False, False
    pred_quote = _normalize_quote(prediction.evidence.quote)
    gold_quote = _normalize_quote(gold.evidence.quote)
    if not pred_quote or not gold_quote:
        return False, False
    same_span = pred_quote in gold_quote or gold_quote in pred_quote
    pred_tokens = _quote_tokens(pred_quote)
    gold_tokens = _quote_tokens(gold_quote)
    union = pred_tokens | gold_tokens
    jaccard = len(pred_tokens & gold_tokens) / len(union) if union else 0
    overlap_agreement = same_span or jaccard >= 0.5
    return same_span, overlap_agreement


def _text_equal(prediction: Any, gold: Any) -> bool:
    return _normalize_quote(str(_value(prediction))) == _normalize_quote(
        str(_value(gold))
    )


def _mean(values: list[float | bool]) -> float | None:
    return float(sum(values) / len(values)) if values else None


def score_cementitious_extraction(
    prediction: CementitiousPaperExtraction,
    gold: CementitiousPaperExtraction,
    *,
    document: DocumentArtifact | None = None,
) -> dict[str, Any]:
    matching = match_records(prediction, gold)
    tp = fp = fn = 0
    accepted = accepted_gold = unsupported_accepted = correct_accepted = 0
    gold_reported = needs_review = abstained = 0
    numeric_errors: list[float] = []
    relative_errors: list[float] = []
    unit_checks: list[bool] = []
    prediction_quote_verified: list[bool] = []
    gold_quote_verified: list[bool] = []
    same_span_checks: list[bool] = []
    overlap_agreement_checks: list[bool] = []
    source_verified_pairs: list[bool] = []
    incomparable_numeric_pairs = 0
    per_field: dict[str, Counter[str]] = {}
    pair_diagnostics = []

    for pair in matching["pairs"]:
        pred_record = prediction.records[pair["prediction_index"]]
        gold_record = gold.records[pair["gold_index"]]
        pred_targets = _record_targets(pred_record)
        gold_targets = _record_targets(gold_record)
        for key in sorted(set(pred_targets) | set(gold_targets)):
            pred = pred_targets.get(key)
            ref = gold_targets.get(key)
            pred_reported = _reported(pred)
            ref_reported = _reported(ref)
            pred_status = _status(pred)
            target_type = key.split(":", 1)[0]
            counts = per_field.setdefault(target_type, Counter())
            if ref_reported:
                gold_reported += 1
                if pred_status == "needs_review":
                    needs_review += 1
                elif not pred_reported:
                    abstained += 1
            if pred_reported and ref_reported:
                accepted += 1
                accepted_gold += 1
                pred_canonical = _canonical_numeric(key, pred)
                ref_canonical = _canonical_numeric(key, ref)
                if pred_canonical is not None and ref_canonical is not None:
                    if pred_canonical[1] != ref_canonical[1]:
                        incomparable_numeric_pairs += 1
                        value_correct = False
                    else:
                        pred_value = pred_canonical[0]
                        ref_value = ref_canonical[0]
                        error = abs(pred_value - ref_value)
                        numeric_errors.append(error)
                        if ref_value != 0:
                            relative_errors.append(error / abs(ref_value))
                        tolerance = max(1e-6, abs(ref_value) * 1e-4)
                        value_correct = error <= tolerance
                        unit_checks.append(True)
                elif isinstance(_value(pred), (int, float)) or isinstance(
                    _value(ref), (int, float)
                ):
                    incomparable_numeric_pairs += 1
                    value_correct = False
                    unit_checks.append(False)
                else:
                    value_correct = _text_equal(pred, ref)
                pred_verified = _verify_evidence(document, pred.evidence)
                ref_verified = _verify_evidence(document, ref.evidence)
                same_span, overlap_agreement = _evidence_span_agreement(
                    pred,
                    ref,
                    prediction_verified=pred_verified,
                    gold_verified=ref_verified,
                )
                if pred_verified is not None:
                    prediction_quote_verified.append(pred_verified)
                if ref_verified is not None:
                    gold_quote_verified.append(ref_verified)
                if same_span is not None:
                    same_span_checks.append(same_span)
                if overlap_agreement is not None:
                    overlap_agreement_checks.append(overlap_agreement)
                if pred_verified is not None and ref_verified is not None:
                    source_verified_pairs.append(
                        pred_verified and ref_verified
                    )
                evidence_correct = (
                    pred_verified is not False
                    and ref_verified is not False
                )
                if value_correct and evidence_correct:
                    tp += 1
                    correct_accepted += 1
                    counts["tp"] += 1
                else:
                    fp += 1
                    fn += 1
                    counts["accepted_error"] += 1
            elif pred_reported and not ref_reported:
                accepted += 1
                unsupported_accepted += 1
                fp += 1
                counts["fp"] += 1
            elif ref_reported and not pred_reported:
                fn += 1
                counts["fn"] += 1
        pair_diagnostics.append(pair)

    for index in matching["unmatched_gold_indices"]:
        targets = _record_targets(gold.records[index])
        missing = sum(_reported(item) for item in targets.values())
        gold_reported += missing
        abstained += missing
        fn += missing
    for index in matching["unmatched_prediction_indices"]:
        targets = _record_targets(prediction.records[index])
        unsupported = sum(_reported(item) for item in targets.values())
        accepted += unsupported
        unsupported_accepted += unsupported
        fp += unsupported

    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None
        and recall is not None
        and precision + recall
        else None
    )
    matched_gold = len(matching["pairs"])
    return {
        "paper_id": gold.source_id,
        "paper_covered": bool(matched_gold),
        "gold_records": len(gold.records),
        "prediction_records": len(prediction.records),
        "matched_records": matched_gold,
        "record_coverage": (
            matched_gold / len(gold.records) if gold.records else None
        ),
        "unmatched_gold_records": [
            gold.records[index].record_id
            for index in matching["unmatched_gold_indices"]
        ],
        "unmatched_prediction_records": [
            prediction.records[index].record_id
            for index in matching["unmatched_prediction_indices"]
        ],
        "record_matches": pair_diagnostics,
        "gold_reported_fields": gold_reported,
        "accepted_fields": accepted,
        "accepted_gold_fields": accepted_gold,
        "unsupported_accepted_fields": unsupported_accepted,
        "correct_accepted_fields": correct_accepted,
        "needs_review_fields": needs_review,
        "abstained_fields": abstained,
        "field_coverage": (
            accepted_gold / gold_reported if gold_reported else None
        ),
        "selective_risk": (
            1 - correct_accepted / accepted if accepted else None
        ),
        "error_acceptance_rate": (
            1 - correct_accepted / accepted if accepted else None
        ),
        "field_true_positive": tp,
        "field_false_positive": fp,
        "field_false_negative": fn,
        "field_precision": precision,
        "field_recall": recall,
        "field_f1": f1,
        "canonical_numeric_mae": _mean(numeric_errors),
        "canonical_numeric_mape": _mean(relative_errors),
        "canonical_unit_accuracy": _mean(unit_checks),
        "incomparable_numeric_pairs": incomparable_numeric_pairs,
        "prediction_quote_source_verification_rate": _mean(
            prediction_quote_verified
        ),
        "gold_quote_source_verification_rate": _mean(gold_quote_verified),
        "source_verified_evidence_pair_rate": _mean(
            source_verified_pairs
        ),
        "same_span_agreement_rate": _mean(same_span_checks),
        "quote_overlap_agreement_rate": _mean(
            overlap_agreement_checks
        ),
        "claim_support_accuracy": None,
        "claim_support_status": (
            "requires_human_gold_evidence_judgement"
        ),
        "unsupported_value_rate": fp / accepted if accepted else None,
        "per_target_type_counts": {
            key: dict(sorted(value.items()))
            for key, value in sorted(per_field.items())
        },
    }


def aggregate_extraction_scores(scores: list[dict[str, Any]]) -> dict[str, Any]:
    tp = sum(score["field_true_positive"] for score in scores)
    fp = sum(score["field_false_positive"] for score in scores)
    fn = sum(score["field_false_negative"] for score in scores)
    accepted = sum(score["accepted_fields"] for score in scores)
    accepted_gold = sum(score["accepted_gold_fields"] for score in scores)
    correct = sum(score["correct_accepted_fields"] for score in scores)
    gold_reported = sum(score["gold_reported_fields"] for score in scores)
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None
        and recall is not None
        and precision + recall
        else None
    )

    def mean_metric(name: str) -> float | None:
        values = [
            score[name] for score in scores if score.get(name) is not None
        ]
        return _mean(values)

    return {
        "papers": len(scores),
        "paper_coverage": (
            sum(score["paper_covered"] for score in scores) / len(scores)
            if scores
            else None
        ),
        "record_coverage": mean_metric("record_coverage"),
        "field_coverage": (
            accepted_gold / gold_reported if gold_reported else None
        ),
        "micro_field_precision": precision,
        "micro_field_recall": recall,
        "micro_field_f1": f1,
        "selective_risk": 1 - correct / accepted if accepted else None,
        "error_acceptance_rate": (
            1 - correct / accepted if accepted else None
        ),
        "needs_review_fields": sum(
            score["needs_review_fields"] for score in scores
        ),
        "abstained_fields": sum(
            score["abstained_fields"] for score in scores
        ),
        "mean_canonical_numeric_mae": mean_metric(
            "canonical_numeric_mae"
        ),
        "mean_canonical_numeric_mape": mean_metric(
            "canonical_numeric_mape"
        ),
        "mean_canonical_unit_accuracy": mean_metric(
            "canonical_unit_accuracy"
        ),
        "incomparable_numeric_pairs": sum(
            score["incomparable_numeric_pairs"] for score in scores
        ),
        "mean_prediction_quote_source_verification_rate": mean_metric(
            "prediction_quote_source_verification_rate"
        ),
        "mean_gold_quote_source_verification_rate": mean_metric(
            "gold_quote_source_verification_rate"
        ),
        "mean_source_verified_evidence_pair_rate": mean_metric(
            "source_verified_evidence_pair_rate"
        ),
        "mean_same_span_agreement_rate": mean_metric(
            "same_span_agreement_rate"
        ),
        "mean_quote_overlap_agreement_rate": mean_metric(
            "quote_overlap_agreement_rate"
        ),
        "claim_support_accuracy": None,
        "claim_support_status": "requires_human_gold_evidence_judgement",
        "mean_unsupported_value_rate": mean_metric(
            "unsupported_value_rate"
        ),
    }
