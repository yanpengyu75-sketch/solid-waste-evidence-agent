from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from .archetypes import KEYWORDS, classify_archetype, plugin_registry
from .generic_schema import (
    Abstention,
    AgentRunResult,
    DocumentArtifact,
    EvidenceSpan,
    GenericPaperExtraction,
)
from .ingest import ingest_document, verify_quote
from .llm_client import LLMClient


def _model_attr(client: Any, name: str, fallback: str) -> str:
    value = getattr(client, name, fallback)
    return str(value() if callable(value) else value)


def _select_source_text(
    document: DocumentArtifact,
    *,
    archetype: str,
    max_chars: int,
) -> tuple[str, list[int]]:
    if document.char_count <= max_chars:
        return document.source_text, [
            page.page_number for page in document.pages
        ]
    keywords = KEYWORDS.get(archetype, {})
    scored: list[tuple[int, int, str]] = []
    for page in document.pages:
        normalized = page.text.casefold()
        score = sum(
            weight * normalized.count(keyword)
            for keyword, weight in keywords.items()
        )
        if page.page_number <= 2:
            score += 2
        scored.append((score, page.page_number, page.text))
    selected: list[tuple[int, str]] = []
    used = 0
    for _, page_number, text in sorted(
        scored, key=lambda item: (-item[0], item[1])
    ):
        block = f"[PAGE {page_number}]\n{text}\n\n"
        if used + len(block) > max_chars and selected:
            continue
        selected.append((page_number, text))
        used += len(block)
        if used >= max_chars:
            break
    selected.sort()
    return (
        "\n\n".join(
            f"[PAGE {page_number}]\n{text}"
            for page_number, text in selected
        ),
        [page_number for page_number, _ in selected],
    )


def _verify_evidence(
    evidence_items: list[tuple[EvidenceSpan, str]],
    document: DocumentArtifact,
) -> list[str]:
    review_items: list[str] = []

    def check(evidence: EvidenceSpan, label: str) -> None:
        if not evidence.quote.strip():
            evidence.verified = False
            evidence.verification_note = "no quote supplied"
            return
        verified, note = verify_quote(
            document,
            page=evidence.page,
            quote=evidence.quote,
        )
        evidence.verified = verified
        evidence.verification_note = note
        if not verified:
            review_items.append(
                f"unverified evidence for {label}: {note}"
            )

    for evidence, label in evidence_items:
        check(evidence, label)
    return review_items


def _semantic_review_items(
    extraction: GenericPaperExtraction,
) -> list[str]:
    items: list[str] = []
    for record in extraction.records:
        for datum in record.fields:
            if datum.status == "needs_review":
                items.append(
                    f"model marked needs_review: "
                    f"{record.record_id}.{datum.name}"
                )
    for datum in extraction.global_fields:
        if datum.status == "needs_review":
            items.append(
                f"model marked needs_review: global.{datum.name}"
            )
    for conflict in extraction.conflicts:
        if conflict.resolution == "unresolved":
            items.append(
                f"unresolved source conflict: "
                f"{conflict.conflict_type}/{conflict.field_name}"
            )
    return items


def _write_json(path: Path, value: Any) -> None:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def run_generic_agent(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    client: LLMClient | Any | None = None,
    max_retries: int = 2,
    max_source_chars: int = 120_000,
) -> AgentRunResult:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    audit: list[dict[str, Any]] = []
    document = ingest_document(input_path)
    _write_json(output / "document.json", document)
    audit.append(
        {
            "event": "ingest",
            "document_id": document.document_id,
            "media_type": document.media_type,
            "pages": len(document.pages),
            "char_count": document.char_count,
            "scanned_pdf_suspected": document.scanned_pdf_suspected,
        }
    )
    model_client = client or LLMClient()
    model_mode = _model_attr(model_client, "mode", "custom_client")
    model_id = _model_attr(model_client, "model", "custom_model")
    run_id = f"run_{uuid.uuid4().hex[:16]}"

    if document.scanned_pdf_suspected:
        result = AgentRunResult(
            run_id=run_id,
            status="abstained",
            document=document,
            selected_archetype="unsupported",
            extraction=None,
            passport=None,
            downstream=None,
            abstention=Abstention(
                stage="ingest",
                reason_code="scanned_pdf_without_ocr",
                message=(
                    "The PDF has too little extractable text. OCR or a "
                    "publisher text export is required."
                ),
            ),
            review_items=["OCR required"],
            audit_log=audit,
            model_mode=model_mode,
            model_id=model_id,
        )
        _write_json(output / "run_result.json", result)
        return result

    archetype, scores = classify_archetype(document.source_text)
    audit.append(
        {
            "event": "classify_archetype",
            "selected": archetype,
            "scores": scores,
        }
    )
    registry = plugin_registry(Path(__file__).resolve().parents[2])
    plugin = registry.get(archetype)
    if plugin is None:
        result = AgentRunResult(
            run_id=run_id,
            status="abstained",
            document=document,
            selected_archetype=archetype,
            extraction=None,
            passport=None,
            downstream=None,
            abstention=Abstention(
                stage="classify_archetype",
                reason_code="unsupported_process_archetype",
                message=(
                    "No deterministic process plugin matches this paper. "
                    "The current scope is concrete material substitution, "
                    "sintered separation membranes, and alkali-activated "
                    "binders with complete batch inventories."
                ),
            ),
            review_items=["new process plugin required"],
            audit_log=audit,
            model_mode=model_mode,
            model_id=model_id,
        )
        _write_json(output / "run_result.json", result)
        return result

    available = getattr(model_client, "available", True)
    if callable(available):
        available = available()
    if not available:
        result = AgentRunResult(
            run_id=run_id,
            status="abstained",
            document=document,
            selected_archetype=archetype,
            extraction=None,
            passport=None,
            downstream=None,
            abstention=Abstention(
                stage="extract",
                reason_code="model_unavailable",
                message=(
                    "No authenticated model client is available for "
                    "source-grounded extraction."
                ),
            ),
            review_items=["authenticate Codex CLI or API"],
            audit_log=audit,
            model_mode=model_mode,
            model_id=model_id,
        )
        _write_json(output / "run_result.json", result)
        return result

    source_text, selected_pages = _select_source_text(
        document,
        archetype=archetype,
        max_chars=max_source_chars,
    )
    audit.append(
        {
            "event": "select_source_pages",
            "selected_pages": selected_pages,
            "selected_chars": len(source_text),
        }
    )
    system, user = plugin.build_prompt(
        document_id=document.document_id,
        source_text=source_text,
    )
    extraction: GenericPaperExtraction | None = None
    extraction_errors: list[str] = []
    for attempt in range(1, max_retries + 2):
        try:
            raw = model_client.chat_json_schema(
                system,
                user,
                plugin.extraction_schema,
                schema_name=f"{archetype}_extraction",
            )
            candidate = plugin.validate_extraction(raw)
            if candidate.document_id != document.document_id:
                raise ValueError(
                    "model returned a document_id different from the input"
                )
            extraction = candidate
            audit.append(
                {
                    "event": "extract",
                    "attempt": attempt,
                    "records": len(
                        getattr(
                            candidate,
                            "records",
                            getattr(candidate, "operations", []),
                        )
                    ),
                    "global_fields": len(
                        getattr(candidate, "global_fields", [])
                    ),
                    "declared_conflicts": len(candidate.conflicts),
                }
            )
            break
        except (ValidationError, ValueError, RuntimeError) as exc:
            extraction_errors.append(
                f"attempt {attempt}: {type(exc).__name__}: {exc}"
            )
            audit.append(
                {
                    "event": "extract_error",
                    "attempt": attempt,
                    "error": str(exc)[:1200],
                }
            )
            user += (
                "\n\nRETRY CORRECTION: The previous response failed "
                "schema or identity validation. Return exactly the requested "
                "schema, retain null for unreported values, and keep "
                f"DOCUMENT_ID exactly {document.document_id}."
            )
    if extraction is None:
        result = AgentRunResult(
            run_id=run_id,
            status="failed",
            document=document,
            selected_archetype=archetype,
            extraction=None,
            passport=None,
            downstream=None,
            abstention=Abstention(
                stage="extract",
                reason_code="structured_extraction_failed",
                message=(
                    "The model did not return a schema-valid extraction "
                    f"after {max_retries + 1} attempts."
                ),
                review_items=extraction_errors,
            ),
            review_items=extraction_errors,
            audit_log=audit,
            model_mode=model_mode,
            model_id=model_id,
        )
        _write_json(output / "run_result.json", result)
        return result

    evidence_reviews = _verify_evidence(
        plugin.evidence_items(extraction), document
    )
    semantic_reviews = plugin.semantic_review_items(extraction)
    _write_json(output / "extraction.json", extraction)
    audit.append(
        {
            "event": "verify_evidence",
            "unverified_count": len(evidence_reviews),
        }
    )
    try:
        plugin_result = plugin.compile_and_run(extraction)
    except (FileNotFoundError, RuntimeError) as exc:
        audit.append(
            {
                "event": "background_resolution_error",
                "error": str(exc),
            }
        )
        result = AgentRunResult(
            run_id=run_id,
            status="abstained",
            document=document,
            selected_archetype=archetype,
            extraction=extraction,
            passport=None,
            downstream=None,
            abstention=Abstention(
                stage="resolve_background_factors",
                reason_code="background_factor_resolution_failed",
                message=str(exc),
            ),
            review_items=[
                "build or review the local background-factor index"
            ],
            audit_log=audit,
            model_mode=model_mode,
            model_id=model_id,
        )
        _write_json(output / "run_result.json", result)
        return result
    review_items = (
        evidence_reviews
        + semantic_reviews
        + plugin_result.review_items
    )
    status = plugin_result.status
    if evidence_reviews and status == "completed":
        status = "needs_review"
    result = AgentRunResult(
        run_id=run_id,
        status=status,
        document=document,
        selected_archetype=archetype,
        extraction=extraction,
        passport=plugin_result.passport,
        downstream=plugin_result.downstream,
        abstention=plugin_result.abstention,
        review_items=review_items,
        audit_log=audit,
        model_mode=model_mode,
        model_id=model_id,
    )
    if result.passport is not None:
        _write_json(output / "passport.json", result.passport)
    if result.downstream is not None:
        _write_json(output / "downstream.json", result.downstream)
    _write_json(output / "run_result.json", result)
    return result
