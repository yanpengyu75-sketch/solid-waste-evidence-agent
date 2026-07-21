from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from solid_waste_lci_agent.llm_client import LLMClient


def test_codex_cli_uses_requested_model_and_reasoning(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    client = LLMClient(
        model="fixture-model",
        reasoning_effort="low",
        timeout=7,
    )
    client.codex_bin = tmp_path / "codex"
    client.codex_bin.write_text("", encoding="utf-8")
    client.codex_auth = tmp_path / "auth.json"
    client.codex_auth.write_text("{}", encoding="utf-8")
    captured: dict[str, object] = {}

    def fake_run(cmd, **kwargs):
        captured["cmd"] = cmd
        captured["timeout"] = kwargs["timeout"]
        output_path = Path(cmd[cmd.index("-o") + 1])
        output_path.write_text(
            json.dumps({"value": "ok"}),
            encoding="utf-8",
        )
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(subprocess, "run", fake_run)
    result = client.chat_json_schema(
        "system",
        "source",
        {
            "type": "object",
            "properties": {"value": {"type": "string"}},
            "required": ["value"],
            "additionalProperties": False,
        },
    )

    cmd = captured["cmd"]
    assert cmd[cmd.index("-m") + 1] == "fixture-model"
    assert 'model_reasoning_effort="low"' in cmd
    assert Path(cmd[cmd.index("-C") + 1]) != Path.cwd()
    assert "--ignore-rules" in cmd
    assert captured["timeout"] == 7
    assert result == {"value": "ok"}


def test_codex_cli_timeout_becomes_compact_runtime_error(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    client = LLMClient(model="fixture-model", timeout=3)
    client.codex_bin = tmp_path / "codex"
    client.codex_bin.write_text("", encoding="utf-8")
    client.codex_auth = tmp_path / "auth.json"
    client.codex_auth.write_text("{}", encoding="utf-8")

    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(
            cmd=cmd,
            timeout=kwargs["timeout"],
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    with pytest.raises(
        RuntimeError,
        match="Codex CLI timed out after 3 seconds",
    ) as exc_info:
        client.chat_json_schema(
            "system",
            "SENSITIVE SOURCE CONTENT",
            {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
            },
        )
    assert "SENSITIVE SOURCE CONTENT" not in str(exc_info.value)
