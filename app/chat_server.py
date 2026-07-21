from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import sys
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC = PROJECT_ROOT / "src"
STATIC_ROOT = Path(__file__).resolve().parent / "static"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from solid_waste_lci_agent.chat_service import ChatService  # noqa: E402


class ChatRequestHandler(BaseHTTPRequestHandler):
    service: ChatService
    server_version = "SolidWasteLCIChat/0.1"

    def log_message(self, format: str, *args) -> None:
        print(f"[chat] {self.address_string()} - {format % args}")

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/session":
            self._get_session(parse_qs(parsed.query))
            return
        if parsed.path == "/api/artifact":
            self._get_artifact(parse_qs(parsed.query))
            return
        self._serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            payload = self._read_json_body()
            if parsed.path == "/api/session":
                state = self.service.create_session(
                    model=str(payload.get("model") or "gpt-5.6-sol"),
                    reasoning_effort=str(
                        payload.get("reasoning_effort") or "low"
                    ),
                    model_timeout=int(
                        payload.get("model_timeout") or 360
                    ),
                    max_retries=int(payload.get("max_retries") or 2),
                )
                self._send_json(state, HTTPStatus.CREATED)
                return
            if parsed.path == "/api/upload":
                encoded = payload.get("content_base64")
                if not isinstance(encoded, str):
                    raise ValueError("缺少文件内容")
                try:
                    content = base64.b64decode(encoded, validate=True)
                except ValueError as exc:
                    raise ValueError("文件编码无效") from exc
                state = self.service.upload(
                    str(payload["session_id"]),
                    filename=str(payload["filename"]),
                    content=content,
                )
                self._send_json(state)
                return
            if parsed.path == "/api/chat":
                state = self.service.send_message(
                    str(payload["session_id"]),
                    str(payload["message"]),
                    model=(
                        str(payload["model"])
                        if payload.get("model")
                        else None
                    ),
                    reasoning_effort=(
                        str(payload["reasoning_effort"])
                        if payload.get("reasoning_effort")
                        else None
                    ),
                    model_timeout=(
                        int(payload["model_timeout"])
                        if payload.get("model_timeout") is not None
                        else None
                    ),
                )
                self._send_json(state, HTTPStatus.ACCEPTED)
                return
            self._send_error_json(
                HTTPStatus.NOT_FOUND,
                "接口不存在",
            )
        except KeyError as exc:
            self._send_error_json(
                HTTPStatus.NOT_FOUND,
                str(exc),
            )
        except (ValueError, RuntimeError) as exc:
            self._send_error_json(
                HTTPStatus.BAD_REQUEST,
                str(exc),
            )
        except Exception as exc:
            self._send_error_json(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                f"{type(exc).__name__}: {exc}",
            )

    def _get_session(self, query: dict[str, list[str]]) -> None:
        try:
            session_id = query.get("session_id", [""])[0]
            self._send_json(self.service.get_session(session_id))
        except KeyError as exc:
            self._send_error_json(HTTPStatus.NOT_FOUND, str(exc))

    def _get_artifact(self, query: dict[str, list[str]]) -> None:
        try:
            session_id = query.get("session_id", [""])[0]
            name = query.get("name", [""])[0]
            path = self.service.artifact_path(session_id, name)
            data = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header(
                "Content-Type",
                "application/json; charset=utf-8",
            )
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{path.name}"',
            )
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)
        except KeyError as exc:
            self._send_error_json(HTTPStatus.NOT_FOUND, str(exc))
        except (ValueError, FileNotFoundError) as exc:
            self._send_error_json(HTTPStatus.NOT_FOUND, str(exc))

    def _serve_static(self, request_path: str) -> None:
        relative = "index.html" if request_path in {"", "/"} else (
            request_path.lstrip("/")
        )
        candidate = (STATIC_ROOT / relative).resolve()
        if STATIC_ROOT.resolve() not in candidate.parents:
            self._send_error_json(
                HTTPStatus.FORBIDDEN,
                "非法路径",
            )
            return
        if not candidate.exists() or not candidate.is_file():
            candidate = STATIC_ROOT / "index.html"
        data = candidate.read_bytes()
        content_type = mimetypes.guess_type(candidate.name)[0]
        self.send_response(HTTPStatus.OK)
        self.send_header(
            "Content-Type",
            f"{content_type or 'application/octet-stream'}; charset=utf-8",
        )
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        if length > 70 * 1024 * 1024:
            raise ValueError("请求体过大")
        raw = self.rfile.read(length)
        value = json.loads(raw.decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("请求必须是 JSON 对象")
        return value

    def _send_json(
        self,
        value: dict,
        status: HTTPStatus = HTTPStatus.OK,
    ) -> None:
        data = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8",
        )
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_error_json(
        self,
        status: HTTPStatus,
        message: str,
    ) -> None:
        self._send_json(
            {"error": message},
            status,
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Start the local conversational solid-waste LCI Agent.",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the browser automatically.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    service = ChatService(PROJECT_ROOT)
    ChatRequestHandler.service = service
    server = ThreadingHTTPServer(
        (args.host, args.port),
        ChatRequestHandler,
    )
    url = f"http://{args.host}:{args.port}"
    print(f"Solid Waste LCI Agent 对话框已启动：{url}")
    print("按 Ctrl+C 停止服务。")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止服务……")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
