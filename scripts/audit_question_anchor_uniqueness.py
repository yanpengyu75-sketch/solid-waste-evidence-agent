from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
from typing import Any
import unicodedata

from solid_waste_lci_agent.evidence_readiness import ReportedOutcome
from solid_waste_lci_agent.ingest import (
    ingest_document,
    normalize_evidence_text,
)


ROOT = Path(__file__).resolve().parents[1]
NUMBER_PATTERN = re.compile(r"(?<![\w.])[-+]?\d+(?:\.\d+)?")


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _numeric_reference_values(
    outcome: ReportedOutcome,
) -> list[float] | None:
    values: list[float] = []
    for value in outcome.values:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
        ):
            return None
        values.append(float(value))
    return values


def _textual_keywords(anchor: dict[str, Any]) -> list[str]:
    keywords: list[str] = []
    for raw in anchor.get("claim_keywords", []):
        normalized = _normalize_for_ambiguity(str(raw))
        # Exclude bare answer values, but retain scientific identifiers such
        # as PyC700. Dropping every keyword that contains a digit made the
        # screen blind to alphanumeric material and catalyst names.
        if not any(character.isalpha() for character in normalized):
            continue
        if len(normalized) >= 3:
            keywords.append(normalized)
    return list(dict.fromkeys(keywords))


def _sentence_candidates(
    source_text: str,
    keywords: list[str],
) -> list[str]:
    source_text = _normalize_for_ambiguity(source_text)
    chunks = re.split(r"(?<=[.!?])\s+", source_text)
    rows: list[tuple[int, str]] = []
    for chunk in chunks:
        normalized = _normalize_for_ambiguity(chunk)
        if len(normalized) < 12:
            continue
        hits = sum(keyword in normalized for keyword in keywords)
        if hits:
            rows.append((hits, chunk.strip()))
    # Keep every keyword-linked sentence rather than only the maximum-overlap
    # sentence. A paper can report a baseline value in one sentence and a
    # higher value under another condition in a second sentence. Restricting
    # the scan to the single best lexical match concealed exactly that type of
    # question-anchor ambiguity.
    rows.sort(key=lambda row: (-row[0], row[1]))
    return list(dict.fromkeys(text for _, text in rows))


def _numbers_near_unit(sentence: str, unit: str | None) -> list[float]:
    normalized = _normalize_for_ambiguity(sentence)
    if not unit:
        return [
            float(match.group())
            for match in NUMBER_PATTERN.finditer(normalized)
        ]
    normalized_unit = _normalize_for_ambiguity(unit)
    if not normalized_unit or any(
        token in normalized_unit
        for token in (" versus ", " and ", "ranking", "condition")
    ):
        return []
    unit_pattern = re.escape(normalized_unit).replace(r"\ ", r"\s*")
    pattern = re.compile(
        rf"(?P<segment>[-+]?\d+(?:\.\d+)?"
        rf"(?:\s*[-–—]\s*[-+]?\d+(?:\.\d+)?)?)"
        rf"\s*{unit_pattern}"
    )
    values: list[float] = []
    for match in pattern.finditer(normalized):
        values.extend(
            float(value)
            for value in NUMBER_PATTERN.findall(match.group("segment"))
        )
    return values


def _normalize_for_ambiguity(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00ad", "")
    text = text.replace("\u200b", "").replace("\ufeff", "")
    text = re.sub(
        r"(?<=[A-Za-z])-\s*\n\s*(?=[A-Za-z])",
        "",
        text,
    )
    text = re.sub(r"[‐‑‒–—−]", "-", text)
    return re.sub(r"\s+", " ", text).strip().casefold()


def audit_question_anchor_uniqueness(
    config_path: Path,
) -> dict[str, Any]:
    config = read_json(config_path)
    rows: list[dict[str, Any]] = []
    for paper in config["papers"]:
        anchor = read_json(ROOT / paper["anchor_path"])
        outcome = ReportedOutcome.model_validate(
            anchor["reference_outcome"]
        )
        reference_values = _numeric_reference_values(outcome)
        source = ROOT / paper["source_path"]
        document = ingest_document(source)
        keywords = _textual_keywords(anchor)
        sentences = _sentence_candidates(
            document.source_text,
            keywords,
        )
        candidate_evidence = []
        for sentence in sentences:
            values = _numbers_near_unit(
                sentence,
                outcome.unit_or_type,
            )
            if not values:
                continue
            normalized_sentence = _normalize_for_ambiguity(sentence)
            candidate_evidence.append(
                {
                    "keyword_hits": [
                        keyword
                        for keyword in keywords
                        if keyword in normalized_sentence
                    ],
                    "values": values,
                    "sentence": sentence,
                }
            )
        candidates = sorted(
            {
                number
                for evidence in candidate_evidence
                for number in evidence["values"]
            }
        )
        if reference_values is None:
            status = "manual_review_required_non_scalar_numeric_shape"
        elif not candidates:
            status = "manual_review_required_no_same_unit_candidate"
        elif all(
            any(
                abs(candidate - expected) <= 1e-6
                for candidate in candidates
            )
            for expected in reference_values
        ) and len(candidates) == len(set(reference_values)):
            status = "unique_numeric_candidate"
        else:
            status = "manual_review_required_multiple_or_mismatched_candidates"
        rows.append(
            {
                "paper_id": paper["paper_id"],
                "doi": paper["doi"],
                "scientific_question": paper["scientific_question"],
                "reference_kind": outcome.kind,
                "reference_values": outcome.values,
                "unit_or_type": outcome.unit_or_type,
                "textual_keywords": keywords,
                "keyword_linked_sentence_count": len(sentences),
                "same_unit_numeric_candidates": candidates,
                "candidate_evidence": candidate_evidence,
                "status": status,
            }
        )
    return {
        "audit_id": (
            config["evaluation_id"]
            + "_question_anchor_uniqueness_diagnostic"
        ),
        "run_timing": (
            "post_run_retroactive_diagnostic_for_v2; required_pre_run_for_"
            "future_challenges"
        ),
        "paper_count": len(rows),
        "unique_numeric_candidate_count": sum(
            row["status"] == "unique_numeric_candidate" for row in rows
        ),
        "manual_review_required_count": sum(
            row["status"].startswith("manual_review_required")
            for row in rows
        ),
        "formal_performance_claim_allowed": False,
        "papers": rows,
        "interpretation": (
            "This deterministic screen does not adjudicate correctness. It "
            "flags question-anchor packets that contain multiple same-unit "
            "numeric candidates or outcome shapes requiring a human "
            "uniqueness check before an Agent run."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Screen frozen question-anchor packets for numeric ambiguity."
        )
    )
    parser.add_argument(
        "--config",
        default="configs/evidence_readiness_external_challenge_v2.json",
    )
    parser.add_argument(
        "--output",
        default=(
            "results/claim_readiness_external_challenge_v2/"
            "question_anchor_uniqueness_diagnostic.json"
        ),
    )
    args = parser.parse_args()
    audit = audit_question_anchor_uniqueness(ROOT / args.config)
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
