from __future__ import annotations

import json
import re
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .generic_agent import run_generic_agent
from .ingest import ingest_document, verify_quote
from .llm_client import LLMClient


ALLOWED_SUFFIXES = {".pdf", ".txt", ".md", ".text"}
ARTIFACT_NAMES = {
    "document.json",
    "extraction.json",
    "passport.json",
    "downstream.json",
    "run_result.json",
}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9\u4e00-\u9fff][\w\-]{1,}")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_filename(filename: str) -> str:
    name = Path(filename).name.strip()
    stem = re.sub(r"[^A-Za-z0-9._\-\u4e00-\u9fff]+", "_", name)
    stem = stem.strip("._") or "paper"
    suffix = Path(stem).suffix.casefold()
    if suffix not in ALLOWED_SUFFIXES:
        raise ValueError("仅支持 PDF、TXT、MD 和 TEXT 文件")
    return stem[:160]


def read_json(path: Path) -> dict[str, Any] | None:
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


@dataclass
class ChatSession:
    session_id: str
    root: Path
    model: str
    reasoning_effort: str
    model_timeout: int
    max_retries: int
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    state: str = "waiting_for_file"
    input_path: Path | None = None
    input_name: str | None = None
    messages: list[dict[str, Any]] = field(default_factory=list)
    task_kind: str | None = None
    error: str | None = None

    @property
    def output_dir(self) -> Path:
        return self.root / "agent_output"

    @property
    def state_path(self) -> Path:
        return self.root / "session_state.json"


class ChatService:
    def __init__(
        self,
        project_root: str | Path,
        *,
        runner: Callable[..., Any] = run_generic_agent,
        client_factory: Callable[..., Any] = LLMClient,
    ):
        self.project_root = Path(project_root).resolve()
        self.sessions_root = (
            self.project_root / "results" / "chat_sessions"
        )
        self.sessions_root.mkdir(parents=True, exist_ok=True)
        self.runner = runner
        self.client_factory = client_factory
        self._sessions: dict[str, ChatSession] = {}
        self._lock = threading.RLock()

    def create_session(
        self,
        *,
        model: str = "gpt-5.6-sol",
        reasoning_effort: str = "low",
        model_timeout: int = 360,
        max_retries: int = 2,
    ) -> dict[str, Any]:
        session_id = uuid.uuid4().hex[:16]
        root = self.sessions_root / session_id
        root.mkdir(parents=True, exist_ok=False)
        session = ChatSession(
            session_id=session_id,
            root=root,
            model=model,
            reasoning_effort=reasoning_effort,
            model_timeout=max(30, min(int(model_timeout), 1800)),
            max_retries=max(0, min(int(max_retries), 5)),
        )
        session.messages.append(
            self._message(
                "assistant",
                "请上传一篇固废资源化论文。上传后，可以直接发送“开始分析”。",
            )
        )
        with self._lock:
            self._sessions[session_id] = session
            self._persist(session)
        return self.get_session(session_id)

    def get_session(self, session_id: str) -> dict[str, Any]:
        with self._lock:
            session = self._require_session(session_id)
            return self._public_state(session)

    def upload(
        self,
        session_id: str,
        *,
        filename: str,
        content: bytes,
    ) -> dict[str, Any]:
        if not content:
            raise ValueError("上传文件为空")
        if len(content) > MAX_UPLOAD_BYTES:
            raise ValueError("文件超过 50 MB 限制")
        clean_name = safe_filename(filename)
        with self._lock:
            session = self._require_session(session_id)
            if session.state == "running":
                raise RuntimeError("Agent 正在运行，暂时不能替换文件")
            upload_dir = session.root / "upload"
            upload_dir.mkdir(parents=True, exist_ok=True)
            for old in upload_dir.iterdir():
                if old.is_file():
                    old.unlink()
            path = upload_dir / clean_name
            path.write_bytes(content)
            ingest_document(path)
            session.input_path = path
            session.input_name = clean_name
            session.state = "ready"
            session.error = None
            session.updated_at = utc_now()
            session.messages.append(
                self._message(
                    "assistant",
                    (
                        f"已接收《{clean_name}》。点击“开始分析”，"
                        "我会建立证据约束的过程图和 Passport。"
                    ),
                )
            )
            self._persist(session)
            return self._public_state(session)

    def send_message(
        self,
        session_id: str,
        message: str,
        *,
        model: str | None = None,
        reasoning_effort: str | None = None,
        model_timeout: int | None = None,
    ) -> dict[str, Any]:
        text = message.strip()
        if not text:
            raise ValueError("消息不能为空")
        with self._lock:
            session = self._require_session(session_id)
            if session.state == "running":
                raise RuntimeError("当前任务尚未完成")
            if model:
                session.model = model.strip()
            if reasoning_effort:
                session.reasoning_effort = reasoning_effort
            if model_timeout is not None:
                session.model_timeout = max(
                    30,
                    min(int(model_timeout), 1800),
                )
            session.messages.append(self._message("user", text))
            session.updated_at = utc_now()
            if session.input_path is None:
                session.messages.append(
                    self._message(
                        "assistant",
                        "请先上传 PDF 或文本文件。",
                    )
                )
                self._persist(session)
                return self._public_state(session)

            result = read_json(session.output_dir / "run_result.json")
            if result is None or self._is_rerun_request(text):
                self._start_task(
                    session,
                    task_kind="analysis",
                    worker=self._analysis_worker,
                )
            else:
                quick = self._quick_answer(session, text)
                if quick is not None:
                    session.messages.append(
                        self._message(
                            "assistant",
                            quick["content"],
                            citations=quick.get("citations", []),
                        )
                    )
                    self._persist(session)
                else:
                    self._start_task(
                        session,
                        task_kind="question",
                        worker=self._question_worker,
                        worker_args=(text,),
                    )
            return self._public_state(session)

    def artifact_path(
        self,
        session_id: str,
        artifact_name: str,
    ) -> Path:
        if artifact_name not in ARTIFACT_NAMES:
            raise ValueError("未知产物")
        with self._lock:
            session = self._require_session(session_id)
            path = session.output_dir / artifact_name
            if not path.exists():
                raise FileNotFoundError(path)
            return path

    def _start_task(
        self,
        session: ChatSession,
        *,
        task_kind: str,
        worker: Callable[..., None],
        worker_args: tuple[Any, ...] = (),
    ) -> None:
        session.state = "running"
        session.task_kind = task_kind
        session.error = None
        session.messages.append(
            self._message(
                "assistant",
                (
                    "正在读取论文、核验证据并编译过程清单……"
                    if task_kind == "analysis"
                    else "正在根据论文证据回答……"
                ),
                status="working",
            )
        )
        self._persist(session)
        thread = threading.Thread(
            target=worker,
            args=(session.session_id, *worker_args),
            daemon=True,
            name=f"solid-waste-chat-{session.session_id}",
        )
        thread.start()

    def _analysis_worker(self, session_id: str) -> None:
        with self._lock:
            session = self._require_session(session_id)
            input_path = session.input_path
            output_dir = session.output_dir
            model = session.model
            effort = session.reasoning_effort
            timeout = session.model_timeout
            retries = session.max_retries
        assert input_path is not None
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
            for name in ARTIFACT_NAMES:
                path = output_dir / name
                if path.exists():
                    path.unlink()
            client = self.client_factory(
                model=model,
                reasoning_effort=effort,
                timeout=timeout,
            )
            result = self.runner(
                input_path,
                output_dir,
                client=client,
                max_retries=retries,
            )
            with self._lock:
                session = self._require_session(session_id)
                session.state = result.status
                session.task_kind = None
                session.updated_at = utc_now()
                self._replace_working_message(
                    session,
                    self._analysis_completion_text(session),
                )
                self._persist(session)
        except Exception as exc:
            with self._lock:
                session = self._require_session(session_id)
                session.state = "failed"
                session.task_kind = None
                session.error = f"{type(exc).__name__}: {exc}"
                session.updated_at = utc_now()
                self._replace_working_message(
                    session,
                    (
                        "运行失败，未生成正式结果。"
                        f"\n\n错误：{session.error}"
                    ),
                )
                self._persist(session)

    def _question_worker(self, session_id: str, question: str) -> None:
        try:
            with self._lock:
                session = self._require_session(session_id)
                model = session.model
                effort = session.reasoning_effort
                timeout = session.model_timeout
                input_path = session.input_path
            assert input_path is not None
            document = ingest_document(input_path)
            context_pages = self._select_question_pages(
                document,
                question,
                max_chars=45_000,
            )
            artifact_context = self._compact_artifact_context(session_id)
            client = self.client_factory(
                model=model,
                reasoning_effort=effort,
                timeout=timeout,
            )
            schema = {
                "type": "object",
                "properties": {
                    "status": {
                        "type": "string",
                        "enum": ["answered", "insufficient_evidence"],
                    },
                    "answer": {"type": "string"},
                    "citations": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "page": {
                                    "type": ["integer", "null"]
                                },
                                "locator": {"type": "string"},
                                "quote": {"type": "string"},
                            },
                            "required": [
                                "page",
                                "locator",
                                "quote",
                            ],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["status", "answer", "citations"],
                "additionalProperties": False,
            }
            system = (
                "你是固废资源化 LCI 论文助手。只能依据给定论文页面和"
                "已生成的 Agent 产物回答，不得联网，不得补写未报告数值。"
                "使用简体中文。每个实质性结论尽量给出原文短引文和页码；"
                "证据不足时明确回答证据不足。"
            )
            user = (
                f"用户问题：{question}\n\n"
                f"AGENT_ARTIFACTS:\n{artifact_context}\n\n"
                f"SOURCE_PAGES:\n{context_pages}"
            )
            raw = client.chat_json_schema(
                system,
                user,
                schema,
                schema_name="paper_followup_answer",
            )
            citations = []
            for item in raw.get("citations", []):
                verified, note = verify_quote(
                    document,
                    page=item.get("page"),
                    quote=item.get("quote", ""),
                )
                citations.append(
                    {
                        **item,
                        "verified": verified,
                        "verification_note": note,
                    }
                )
            unverified = sum(
                not item["verified"] for item in citations
            )
            answer = str(raw.get("answer") or "证据不足。")
            if unverified:
                answer += (
                    f"\n\n注：有 {unverified} 条模型引用未能在声明页"
                    "精确核验，请人工复查。"
                )
            with self._lock:
                session = self._require_session(session_id)
                session.state = self._result_state(session)
                session.task_kind = None
                session.updated_at = utc_now()
                self._replace_working_message(
                    session,
                    answer,
                    citations=citations,
                )
                self._persist(session)
        except Exception as exc:
            with self._lock:
                session = self._require_session(session_id)
                session.state = self._result_state(session)
                session.task_kind = None
                session.error = f"{type(exc).__name__}: {exc}"
                session.updated_at = utc_now()
                self._replace_working_message(
                    session,
                    (
                        "本次追问未完成。原有分析结果未受影响。"
                        f"\n\n错误：{session.error}"
                    ),
                )
                self._persist(session)

    def _quick_answer(
        self,
        session: ChatSession,
        text: str,
    ) -> dict[str, Any] | None:
        lowered = text.casefold()
        summary = self._result_summary(session)
        if summary is None:
            return None
        if any(term in lowered for term in ("帮助", "能做什么", "怎么问")):
            return {
                "content": (
                    "你可以问：\n"
                    "1. 这篇论文的工艺流程是什么？\n"
                    "2. 哪些字段缺失，为什么不能完成 LCA？\n"
                    "3. 证据核验通过了多少？\n"
                    "4. 当前功能单位和系统边界是什么？\n"
                    "5. 导出 Passport 和下游诊断。\n\n"
                    "其他具体问题会调用模型，并要求返回页码和原句。"
                )
            }
        if any(term in lowered for term in ("缺失", "问题", "复核", "review")):
            items = summary["review_items"]
            content = "当前需要复核的主要问题："
            if items:
                content += "\n" + "\n".join(
                    f"{index}. {item}"
                    for index, item in enumerate(items[:20], start=1)
                )
                if len(items) > 20:
                    content += f"\n…另有 {len(items) - 20} 项。"
            else:
                content += "\n没有登记的复核项。"
            return {"content": content}
        if any(
            term in lowered
            for term in ("过程图", "流程", "单元操作", "operation")
        ):
            operations = summary["operations"]
            lines = [
                (
                    f"{index}. {item['name']} "
                    f"（{item['operation_type']}）"
                )
                for index, item in enumerate(operations, start=1)
            ]
            return {
                "content": (
                    f"当前摘要包含 {summary['inventory_count']} 个清单项、"
                    f"{len(operations)} 个工艺节点：\n"
                    + ("\n".join(lines) if lines else "未形成操作节点。")
                )
            }
        if any(term in lowered for term in ("证据", "页码", "引用")):
            evidence = summary["evidence"]
            return {
                "content": (
                    f"共登记 {evidence['total']} 条证据，"
                    f"{evidence['verified']} 条已在声明页精确核验，"
                    f"{evidence['unverified']} 条需要人工复查。"
                )
            }
        if any(term in lowered for term in ("lca", "碳", "环境", "影响")):
            impacts = summary.get("impacts")
            if impacts:
                lines = [
                    f"- {name}: {value}"
                    for name, value in impacts.items()
                ]
                return {
                    "content": "已生成的环境指标：\n" + "\n".join(lines)
                }
            unresolved = summary.get("unresolved", [])
            return {
                "content": (
                    "当前没有输出数值 LCIA。系统没有用缺失数据进行估算。"
                    "\n主要阻断项：\n"
                    + "\n".join(f"- {item}" for item in unresolved[:15])
                )
            }
        if any(term in lowered for term in ("导出", "下载", "文件")):
            names = [item["name"] for item in summary["artifacts"]]
            return {
                "content": (
                    "右侧“可下载产物”中可以下载：\n"
                    + "\n".join(f"- {name}" for name in names)
                )
            }
        if any(term in lowered for term in ("状态", "结果", "总结")):
            return {"content": self._summary_text(summary)}
        return None

    def _analysis_completion_text(self, session: ChatSession) -> str:
        summary = self._result_summary(session)
        if summary is None:
            return "分析结束，但没有找到可读取的结果文件。"
        text = self._summary_text(summary)
        if summary["status"] == "needs_review":
            text += (
                "\n\n结果已生成，但仍有缺值或证据问题。"
                "你可以继续问“有哪些缺失项？”或“展示过程图”。"
            )
        elif summary["status"] == "completed":
            text += "\n\n可以继续询问环境热点、排序或具体证据。"
        elif summary["status"] in {"abstained", "failed"}:
            text += "\n\n可以询问失败阶段和需要补充的材料。"
        return text

    def _summary_text(self, summary: dict[str, Any]) -> str:
        return (
            f"分析状态：{summary['status']}\n"
            f"工艺路由：{summary['archetype']}\n"
            f"废物：{', '.join(summary['waste_names']) or '未识别'}\n"
            f"资源化路径：{summary['valorization_route'] or '未报告'}\n"
            f"目标产品：{summary['target_product'] or '未报告'}\n"
            f"过程规模：{summary['inventory_count']} 个清单项，"
            f"{len(summary['operations'])} 个工艺节点\n"
            f"证据核验：{summary['evidence']['verified']}/"
            f"{summary['evidence']['total']}"
        )

    def _result_summary(
        self,
        session: ChatSession,
    ) -> dict[str, Any] | None:
        result = read_json(session.output_dir / "run_result.json")
        if result is None:
            return None
        extraction = read_json(session.output_dir / "extraction.json") or {}
        passport = read_json(session.output_dir / "passport.json") or {}
        downstream = read_json(session.output_dir / "downstream.json") or {}
        operations = self._display_operations(extraction)
        flows = extraction.get("flows", [])
        inventory_count = self._inventory_count(extraction)
        evidence_items = self._collect_evidence(extraction)
        artifacts = [
            {
                "name": name,
                "bytes": (session.output_dir / name).stat().st_size,
            }
            for name in sorted(ARTIFACT_NAMES)
            if (session.output_dir / name).exists()
        ]
        return {
            "status": result.get("status", session.state),
            "archetype": result.get("selected_archetype", "unknown"),
            "waste_names": (
                extraction.get("waste_names")
                or passport.get("waste_names")
                or []
            ),
            "valorization_route": (
                extraction.get("valorization_route")
                or passport.get("valorization_route")
            ),
            "target_product": (
                extraction.get("target_product")
                or passport.get("target_product")
            ),
            "functional_unit": (
                extraction.get("functional_unit")
                or passport.get("functional_unit")
            ),
            "flow_count": len(flows),
            "inventory_count": inventory_count,
            "variant_count": len(extraction.get("records", [])),
            "operations": operations,
            "evidence": {
                "total": len(evidence_items),
                "verified": sum(
                    bool(item.get("verified")) for item in evidence_items
                ),
                "unverified": sum(
                    not bool(item.get("verified"))
                    for item in evidence_items
                ),
            },
            "review_items": result.get("review_items", []),
            "unresolved": downstream.get("unresolved", []),
            "impacts": downstream.get(
                "impacts_per_functional_output"
            ),
            "artifacts": artifacts,
            "abstention": result.get("abstention"),
        }

    def _inventory_count(self, extraction: dict[str, Any]) -> int:
        flows = extraction.get("flows", [])
        if flows:
            return len(flows)
        return sum(
            datum.get("status") == "reported"
            for record in extraction.get("records", [])
            for datum in record.get("fields", [])
        ) + sum(
            datum.get("status") == "reported"
            for datum in extraction.get("global_fields", [])
        )

    def _display_operations(
        self,
        extraction: dict[str, Any],
    ) -> list[dict[str, Any]]:
        source_operations = extraction.get("operations", [])
        if source_operations:
            return [
                {
                    "operation_id": item.get("operation_id"),
                    "name": item.get("name") or item.get("operation_id"),
                    "operation_type": item.get(
                        "operation_type",
                        "other",
                    ),
                    "input_flow_ids": item.get("input_flow_ids", []),
                    "output_flow_ids": item.get("output_flow_ids", []),
                }
                for item in source_operations
            ]

        archetype = str(extraction.get("archetype") or "unknown")
        records = extraction.get("records", [])
        global_fields = {
            str(item.get("name")): item
            for item in extraction.get("global_fields", [])
        }

        def is_reported(name: str) -> bool:
            item = global_fields.get(name, {})
            return (
                item.get("status") == "reported"
                and item.get("value") is not None
            )

        def is_reported_true(name: str) -> bool:
            item = global_fields.get(name, {})
            return (
                item.get("status") == "reported"
                and item.get("value") is True
            )

        operations: list[dict[str, Any]] = []

        def add(name: str, operation_type: str) -> None:
            operations.append(
                {
                    "operation_id": f"display_{len(operations) + 1}",
                    "name": name,
                    "operation_type": operation_type,
                    "input_flow_ids": [],
                    "output_flow_ids": [],
                }
            )

        if archetype == "material_substitution":
            if is_reported_true("crushing_reported"):
                add("破碎", "size_reduction")
            if is_reported_true("milling_reported"):
                add("研磨", "size_reduction")
            if records:
                add("替代配方与成型", "material_substitution")
        elif archetype == "separation_membrane":
            if records:
                add("膜材料配方", "mixing_formulation")
            if is_reported("sintering_temperature_c"):
                add("烧结", "thermal_treatment")
            has_flux = any(
                datum.get("status") == "reported"
                and "flux" in str(datum.get("name", ""))
                for record in records
                for datum in record.get("fields", [])
            )
            if is_reported("transmembrane_pressure_bar") or has_flux:
                add("膜分离测试", "separation")
        elif archetype == "alkali_activated_binder":
            if (
                is_reported("drying_temperature_c")
                or is_reported("drying_duration_h")
            ):
                add("干燥", "drying")
            if is_reported("grinding_size_um"):
                add("研磨", "size_reduction")
            if records:
                add("碱激发配料与混合", "mixing_reaction")
            has_curing = any(
                datum.get("status") == "reported"
                and str(datum.get("name", "")).startswith("curing_")
                for record in records
                for datum in record.get("fields", [])
            )
            if has_curing:
                add("养护", "curing")
        elif records:
            add("已抽取工艺记录", archetype)

        return operations

    def _collect_evidence(
        self,
        extraction: dict[str, Any],
    ) -> list[dict[str, Any]]:
        evidence: list[dict[str, Any]] = []
        for flow in extraction.get("flows", []):
            item = flow.get("quantity", {}).get("evidence")
            if isinstance(item, dict):
                evidence.append(item)
        for operation in extraction.get("operations", []):
            item = operation.get("evidence")
            if isinstance(item, dict):
                evidence.append(item)
            for name in ("electricity", "heat", "temperature", "duration"):
                quantity = operation.get(name, {})
                if quantity.get("status") == "reported":
                    item = quantity.get("evidence")
                    if isinstance(item, dict):
                        evidence.append(item)
        for metric in extraction.get("performance_metrics", []):
            item = metric.get("quantity", {}).get("evidence")
            if isinstance(item, dict):
                evidence.append(item)
        for record in extraction.get("records", []):
            for datum in record.get("fields", []):
                item = datum.get("evidence")
                if isinstance(item, dict):
                    evidence.append(item)
        for datum in extraction.get("global_fields", []):
            item = datum.get("evidence")
            if isinstance(item, dict):
                evidence.append(item)
        return evidence

    def _compact_artifact_context(self, session_id: str) -> str:
        with self._lock:
            session = self._require_session(session_id)
            summary = self._result_summary(session) or {}
            extraction = (
                read_json(session.output_dir / "extraction.json") or {}
            )
        compact = {
            "summary": summary,
            "extraction": extraction,
        }
        text = json.dumps(compact, ensure_ascii=False)
        return text[:50_000]

    def _select_question_pages(
        self,
        document: Any,
        question: str,
        *,
        max_chars: int,
    ) -> str:
        tokens = {
            token.casefold()
            for token in TOKEN_PATTERN.findall(question)
            if len(token) >= 2
        }
        scored = []
        for page in document.pages:
            normalized = page.text.casefold()
            score = sum(normalized.count(token) for token in tokens)
            if page.page_number <= 2:
                score += 1
            scored.append((score, page.page_number, page.text))
        selected = []
        used = 0
        for _, page_number, text in sorted(
            scored,
            key=lambda item: (-item[0], item[1]),
        ):
            block = f"[PAGE {page_number}]\n{text}\n\n"
            if used + len(block) > max_chars and selected:
                continue
            selected.append((page_number, text))
            used += len(block)
            if used >= max_chars:
                break
        selected.sort()
        return "\n\n".join(
            f"[PAGE {page}]\n{text}" for page, text in selected
        )

    def _public_state(self, session: ChatSession) -> dict[str, Any]:
        return {
            "session_id": session.session_id,
            "state": session.state,
            "task_kind": session.task_kind,
            "input_name": session.input_name,
            "model": session.model,
            "reasoning_effort": session.reasoning_effort,
            "model_timeout": session.model_timeout,
            "max_retries": session.max_retries,
            "created_at": session.created_at,
            "updated_at": session.updated_at,
            "messages": session.messages,
            "error": session.error,
            "summary": self._result_summary(session),
        }

    def _persist(self, session: ChatSession) -> None:
        write_json(
            session.state_path,
            {
                "session_id": session.session_id,
                "state": session.state,
                "task_kind": session.task_kind,
                "input_name": session.input_name,
                "input_path": (
                    str(session.input_path)
                    if session.input_path is not None
                    else None
                ),
                "model": session.model,
                "reasoning_effort": session.reasoning_effort,
                "model_timeout": session.model_timeout,
                "max_retries": session.max_retries,
                "created_at": session.created_at,
                "updated_at": session.updated_at,
                "messages": session.messages,
                "error": session.error,
            },
        )

    def _require_session(self, session_id: str) -> ChatSession:
        session = self._sessions.get(session_id)
        if session is None:
            raise KeyError("会话不存在或服务已经重启")
        return session

    def _result_state(self, session: ChatSession) -> str:
        result = read_json(session.output_dir / "run_result.json")
        return (
            str(result.get("status"))
            if result is not None
            else "ready"
        )

    def _replace_working_message(
        self,
        session: ChatSession,
        content: str,
        *,
        citations: list[dict[str, Any]] | None = None,
    ) -> None:
        for message in reversed(session.messages):
            if (
                message["role"] == "assistant"
                and message.get("status") == "working"
            ):
                message["content"] = content
                message["status"] = "done"
                message["citations"] = citations or []
                message["updated_at"] = utc_now()
                return
        session.messages.append(
            self._message(
                "assistant",
                content,
                citations=citations or [],
            )
        )

    def _message(
        self,
        role: str,
        content: str,
        *,
        status: str = "done",
        citations: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        return {
            "message_id": uuid.uuid4().hex[:12],
            "role": role,
            "content": content,
            "status": status,
            "citations": citations or [],
            "created_at": utc_now(),
        }

    @staticmethod
    def _is_rerun_request(text: str) -> bool:
        lowered = text.casefold()
        return any(
            term in lowered
            for term in (
                "重新分析",
                "重新运行",
                "再分析",
                "rerun",
                "re-run",
            )
        )
