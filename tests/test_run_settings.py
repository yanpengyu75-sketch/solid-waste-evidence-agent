from __future__ import annotations

import json
from pathlib import Path

import pytest

from solid_waste_lci_agent.run_settings import load_run_settings


ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("filename", "expected_chars"),
    [
        ("formal_generic_evaluation_run_v1.json", 60_000),
        ("cementitious_development_run_v1.json", 45_000),
    ],
)
def test_versioned_run_settings_are_valid(
    filename: str,
    expected_chars: int,
) -> None:
    settings, digest = load_run_settings(ROOT / "configs" / filename)
    assert settings.reasoning_effort == "low"
    assert settings.model == (
        "gpt-5.6-sol"
        if filename == "formal_generic_evaluation_run_v1.json"
        else "gpt-5.4-mini"
    )
    assert settings.max_source_chars == expected_chars
    assert settings.model_timeout_seconds == 240
    assert settings.max_retries == (
        1
        if filename == "formal_generic_evaluation_run_v1.json"
        else 0
    )
    assert len(digest) == 64


def test_formal_run_config_forbids_silent_override_policy() -> None:
    payload = json.loads(
        (
            ROOT / "configs/formal_generic_evaluation_run_v1.json"
        ).read_text(encoding="utf-8")
    )
    assert "non-formal" in payload["override_policy"]
    assert "cannot be used to modify" in payload["claim_boundary"]
