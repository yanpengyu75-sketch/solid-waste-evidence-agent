from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import tempfile
import urllib.error
import urllib.request


class LLMClient:
    def __init__(
        self,
        model: str | None = None,
        base_url: str | None = None,
        *,
        reasoning_effort: str | None = None,
        timeout: int = 360,
    ):
        self.api_key = os.getenv("OPENAI_API_KEY")
        self.codex_bin = pathlib.Path(
            "/Applications/ChatGPT.app/Contents/Resources/codex"
        )
        self.codex_auth = pathlib.Path.home() / ".codex" / "auth.json"
        self.codex_config = (
            pathlib.Path.home() / ".codex" / "config.toml"
        )
        configured_model = None
        configured_reasoning_effort = None
        if self.codex_config.exists():
            config_text = self.codex_config.read_text()
            match = re.search(
                r'(?m)^model\s*=\s*"([^"]+)"',
                config_text,
            )
            configured_model = match.group(1) if match else None
            effort_match = re.search(
                r'(?m)^model_reasoning_effort\s*=\s*"([^"]+)"',
                config_text,
            )
            configured_reasoning_effort = (
                effort_match.group(1) if effort_match else None
            )
        self.model = (
            model
            or os.getenv("OPENAI_MODEL")
            or configured_model
            or "gpt-4o-mini"
        )
        self.reasoning_effort = (
            reasoning_effort
            or os.getenv("OPENAI_REASONING_EFFORT")
            or configured_reasoning_effort
        )
        self.timeout = timeout
        self.base_url = (
            base_url
            or os.getenv(
                "OPENAI_BASE_URL",
                "https://api.openai.com/v1",
            )
        ).rstrip("/")

    @property
    def available(self) -> bool:
        return self.http_available or self.codex_cli_available

    @property
    def http_available(self) -> bool:
        return bool(
            self.api_key
            and self.api_key not in {"你的密钥", "YOUR_API_KEY"}
        )

    @property
    def codex_cli_available(self) -> bool:
        return self.codex_bin.exists() and self.codex_auth.exists()

    @property
    def mode(self) -> str:
        if self.http_available:
            return "http_api"
        if self.codex_cli_available:
            return "codex_cli"
        return "unavailable"

    def chat_json(self, system: str, user: str, temperature: float = 0.0) -> dict:
        schema = {
            "type": "object",
            "properties": {
                "fields": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string"},
                            "value": {
                                "type": [
                                    "number",
                                    "string",
                                    "null",
                                ]
                            },
                            "unit": {
                                "type": ["string", "null"]
                            },
                            "basis": {
                                "type": ["string", "null"]
                            },
                            "locator": {"type": "string"},
                            "quote": {"type": "string"},
                            "status": {
                                "type": "string",
                                "enum": [
                                    "reported",
                                    "not_reported",
                                    "needs_review",
                                ],
                            },
                        },
                        "required": [
                            "name",
                            "value",
                            "unit",
                            "basis",
                            "locator",
                            "quote",
                            "status",
                        ],
                        "additionalProperties": False,
                    },
                }
            },
            "required": ["fields"],
            "additionalProperties": False,
        }
        return self.chat_json_schema(
            system,
            user,
            schema,
            schema_name="extracted_fields",
            temperature=temperature,
        )

    def chat_json_schema(
        self,
        system: str,
        user: str,
        schema: dict,
        *,
        schema_name: str = "structured_result",
        temperature: float = 0.0,
        timeout: int | None = None,
    ) -> dict:
        resolved_timeout = timeout or self.timeout
        if self.http_available:
            return self._chat_json_http(
                system,
                user,
                temperature,
                schema=schema,
                schema_name=schema_name,
            )
        if self.codex_cli_available:
            return self._chat_json_codex_cli(
                system,
                user,
                schema=schema,
                timeout=resolved_timeout,
            )
        raise RuntimeError(
            "No HTTP API key or Codex CLI authentication is available"
        )

    def _chat_json_http(
        self,
        system: str,
        user: str,
        temperature: float = 0.0,
        *,
        schema: dict | None = None,
        schema_name: str = "structured_result",
    ) -> dict:
        if not self.http_available:
            raise RuntimeError("OPENAI_API_KEY is not available in this process")
        payload = {
            "model": self.model,
            "temperature": temperature,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "response_format": (
                {
                    "type": "json_schema",
                    "json_schema": {
                        "name": schema_name,
                        "strict": True,
                        "schema": schema,
                    },
                }
                if schema is not None
                else {"type": "json_object"}
            ),
        }
        req = urllib.request.Request(
            self.base_url + "/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "ignore")
            raise RuntimeError(f"LLM HTTP {e.code}: {detail[:500]}") from e
        content = body["choices"][0]["message"]["content"]
        return json.loads(content)

    def _chat_json_codex_cli(
        self,
        system: str,
        user: str,
        *,
        schema: dict | None = None,
        timeout: int = 360,
    ) -> dict:
        """Use the authenticated Codex CLI when the desktop login is not exported."""
        if schema is None:
            raise ValueError("Codex CLI structured output requires a schema")
        prompt = (
            system
            + "\n\nExtract the requested process data from the following source. "
              "Do not inspect files or call tools. Return only the schema result.\n\nSOURCE:\n"
            + user
        )
        with tempfile.TemporaryDirectory(prefix="solid_waste_codex_") as td:
            td_path = pathlib.Path(td)
            isolated_workspace = td_path / "workspace"
            isolated_workspace.mkdir()
            schema_path = td_path / "schema.json"
            output_path = td_path / "last_message.json"
            schema_path.write_text(json.dumps(schema), encoding="utf-8")
            cmd = [
                str(self.codex_bin),
                "-m",
                self.model,
                "-a",
                "never",
                "-s",
                "read-only",
                "-C",
                str(isolated_workspace),
            ]
            if self.reasoning_effort:
                cmd.extend(
                    [
                        "-c",
                        (
                            "model_reasoning_effort="
                            f'"{self.reasoning_effort}"'
                        ),
                    ]
                )
            cmd.extend(
                [
                    "exec",
                    "--ephemeral",
                    "--skip-git-repo-check",
                    "--ignore-rules",
                    "--output-schema",
                    str(schema_path),
                    "-o",
                    str(output_path),
                    prompt,
                ]
            )
            try:
                proc = subprocess.run(
                    cmd,
                    text=True,
                    capture_output=True,
                    timeout=timeout,
                )
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError(
                    f"Codex CLI timed out after {timeout} seconds"
                ) from exc
            if proc.returncode != 0:
                detail = (proc.stderr or proc.stdout)[-1200:]
                raise RuntimeError(
                    f"Codex CLI failed ({proc.returncode}): {detail}"
                )
            return json.loads(output_path.read_text(encoding="utf-8"))
