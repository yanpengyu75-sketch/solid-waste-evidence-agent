from __future__ import annotations

import re
from typing import Any

from .generic_schema import DocumentArtifact


NUMBER_PATTERN = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(])")
UNIT_PATTERN = re.compile(
    r"(?:%|°\s*C|MPa|GPa|mg\s*[gL]-?1|mg/g|mmol|mol|"
    r"kWh|kg|g/L|h\b|min\b|days?\b|cycles?\b|t/ha|"
    r"kg\s*CO2|CO2-eq)",
    re.IGNORECASE,
)

DECISION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "hotspot",
        re.compile(
            r"\b(?:largest|dominant|main|major)\s+contribut"
            r"|\benvironmental hotspot\b",
            re.IGNORECASE,
        ),
    ),
    (
        "ranking",
        re.compile(
            r"\b(?:ranked?|ranking|followed by|in the order of)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "optimum",
        re.compile(
            r"\b(?:optimal|optimum|optimized|optimised)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "curve_extremum",
        re.compile(
            r"\b(?:maximum|minimum|highest|lowest|peak)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "top1_choice",
        re.compile(
            r"\b(?:best|most effective|most efficient|superior|"
            r"outperformed|preferred)\b",
            re.IGNORECASE,
        ),
    ),
]

COMPARISON_PATTERN = re.compile(
    r"\b(?:compared with|compared to|than|versus|relative to|"
    r"among|whereas|respectively)\b",
    re.IGNORECASE,
)
RESULT_PATTERN = re.compile(
    r"\b(?:result|performance|yield|recovery|removal|conversion|"
    r"capacity|strength|emission|impact|cost|efficiency|selectivity)\b",
    re.IGNORECASE,
)


def _sentences(text: str) -> list[str]:
    normalized = re.sub(r"\s+", " ", text).strip()
    if not normalized:
        return []
    return [
        sentence.strip()
        for sentence in SENTENCE_SPLIT.split(normalized)
        if 40 <= len(sentence.strip()) <= 900
    ]


def _decision_type(sentence: str) -> tuple[str | None, str | None]:
    for decision_type, pattern in DECISION_PATTERNS:
        match = pattern.search(sentence)
        if match:
            return decision_type, match.group(0)
    return None, None


def find_decision_anchors(
    document: DocumentArtifact,
) -> list[dict[str, Any]]:
    candidates = []
    for page in document.pages:
        page_start = page.text[:500].casefold()
        if "references" in page_start:
            continue
        for sentence in _sentences(page.text):
            decision_type, matched_phrase = _decision_type(sentence)
            if decision_type is None:
                continue
            numbers = NUMBER_PATTERN.findall(sentence)
            units = UNIT_PATTERN.findall(sentence)
            if not numbers or not units:
                continue
            comparison = bool(COMPARISON_PATTERN.search(sentence))
            result_term = bool(RESULT_PATTERN.search(sentence))
            score = 6
            score += min(len(numbers), 3)
            score += 3 if units else 0
            score += 2 if comparison else 0
            score += 2 if result_term else 0
            score += 1 if 80 <= len(sentence) <= 500 else 0
            if re.search(r"\bet al\.\b|\bdoi:\b", sentence, re.I):
                score -= 4
            candidates.append(
                {
                    "decision_type": decision_type,
                    "matched_phrase": matched_phrase,
                    "page": page.page_number,
                    "quote": sentence,
                    "numeric_tokens": numbers,
                    "unit_tokens": units,
                    "comparison_cue": comparison,
                    "result_cue": result_term,
                    "score": score,
                }
            )
    return sorted(
        candidates,
        key=lambda item: (
            -int(item["score"]),
            int(item["page"]),
            item["quote"],
        ),
    )


def summarize_decision_anchor_candidates(
    document: DocumentArtifact,
) -> dict[str, Any]:
    candidates = find_decision_anchors(document)
    top = candidates[0] if candidates else None
    second_score = candidates[1]["score"] if len(candidates) > 1 else None
    margin = (
        int(top["score"]) - int(second_score)
        if top is not None and second_score is not None
        else int(top["score"]) if top is not None
        else None
    )
    return {
        "status": (
            "machine_provisional_decision_anchor_candidate"
            if top is not None
            else "no_machine_decision_anchor_candidate"
        ),
        "candidate_span_count": len(candidates),
        "top_anchor": top,
        "top_score_margin": margin,
        "anchor_is_unique_by_score": bool(
            top is not None and (second_score is None or margin >= 2)
        ),
        "all_candidates": candidates,
    }
