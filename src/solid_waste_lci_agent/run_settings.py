from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field


class ModelRunSettings(BaseModel):
    run_config_id: str
    version: str
    frozen_at: str
    model: str
    reasoning_effort: Literal["none", "minimal", "low", "medium", "high", "xhigh"]
    model_timeout_seconds: int = Field(ge=30, le=1800)
    max_source_chars: int = Field(ge=10_000, le=500_000)
    max_retries: int = Field(ge=0, le=5)
    temperature_policy: str
    override_policy: str
    claim_boundary: str


def load_run_settings(
    path: str | Path,
) -> tuple[ModelRunSettings, str]:
    path = Path(path)
    raw = path.read_bytes()
    settings = ModelRunSettings.model_validate_json(raw)
    return settings, hashlib.sha256(raw).hexdigest()


def settings_payload(
    settings: ModelRunSettings,
    *,
    config_path: str,
    config_sha256: str,
) -> dict[str, object]:
    payload = settings.model_dump(mode="json")
    payload["config_path"] = config_path
    payload["config_sha256"] = config_sha256
    return payload
