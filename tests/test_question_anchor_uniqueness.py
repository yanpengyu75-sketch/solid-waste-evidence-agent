from __future__ import annotations

from scripts.audit_question_anchor_uniqueness import (
    _numbers_near_unit,
    _sentence_candidates,
    _textual_keywords,
)


def test_same_unit_numeric_candidates_exclude_other_units() -> None:
    sentence = (
        "PyC700 showed 2829.7 mg g−1 at 25 °C and "
        "6368.4 mg g−1 at 60 °C."
    )
    assert _numbers_near_unit(sentence, "mg g−1") == [
        2829.7,
        6368.4,
    ]


def test_same_unit_numeric_candidates_preserve_range_hyphen() -> None:
    assert _numbers_near_unit(
        "Permeance was 11.3-12.5 LMHB.",
        "LMHB",
    ) == [11.3, 12.5]


def test_sentence_candidates_keep_best_keyword_overlap() -> None:
    text = (
        "Gold recovery was studied. "
        "PyC700 gold recovery capacity reached 2829.7 mg g−1. "
        "Another sorbent capacity was lower."
    )
    rows = _sentence_candidates(
        text,
        ["pyc700", "gold recovery capacity"],
    )
    assert rows == [
        "pyc700 gold recovery capacity reached 2829.7 mg g-1."
    ]


def test_sentence_candidates_keep_lower_overlap_conflict_sentence() -> None:
    text = (
        "PyC700 gold recovery capacity reached 2829.7 mg g−1. "
        "At 60 °C, PyC700 achieved Qm of 6368.4 mg g−1."
    )
    rows = _sentence_candidates(
        text,
        ["pyc700", "gold recovery capacity"],
    )
    assert len(rows) == 2
    assert any("2829.7" in row for row in rows)
    assert any("6368.4" in row for row in rows)


def test_textual_keywords_retain_alphanumeric_material_identifier() -> None:
    assert _textual_keywords(
        {
            "claim_keywords": [
                "gold recovery capacity",
                "PyC700",
                "2829.7",
            ]
        }
    ) == ["gold recovery capacity", "pyc700"]
