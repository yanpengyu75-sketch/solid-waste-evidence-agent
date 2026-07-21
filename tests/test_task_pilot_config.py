from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_thermochemical_pilot_is_development_only() -> None:
    config = json.loads(
        (
            ROOT
            / "configs/task_pilots/thermochemical_development_v1.json"
        ).read_text(encoding="utf-8")
    )
    assert config["role"] == "task_schema_development"
    assert config["used_for_tuning"]
    assert not config["eligible_for_formal_evaluation"]
    assert len(config["papers"]) == 3
    assert all(paper["source_url"].endswith(".pdf") for paper in config["papers"])
