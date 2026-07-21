from __future__ import annotations

import json
import math
import re
import uuid
from pathlib import Path
from typing import Any, Literal

import pint
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .generic_schema import DocumentArtifact, ExtractedRecord
from .ingest import ingest_document, verify_quote
from .llm_client import LLMClient
from .task_compiler import (
    CompiledTask,
    TaskField,
    TaskSpec,
    compile_task_spec,
    load_task_spec,
)

UNIT_REGISTRY = pint.UnitRegistry(autoconvert_offset_to_baseunit=True)


class TaskAgentStrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskPaperExtraction(TaskAgentStrictModel):
    document_id: str
    task_id: str
    records: list[ExtractedRecord]
    notes: list[str] = Field(default_factory=list)


class TaskPaperFieldClaim(TaskAgentStrictModel):
    record_id: str
    name: str
    value: float | int | str | bool | None
    unit: str | None
    basis: str | None
    status: Literal["reported", "not_reported", "needs_review"]
    page: int | None
    locator: str
    table_or_figure: str | None
    quote: str
    evidence_type: Literal[
        "text",
        "table",
        "figure",
        "figure_digitized",
        "supplement",
    ]


class TaskPaperFieldClaimBatch(TaskAgentStrictModel):
    document_id: str
    task_id: str
    fields: list[TaskPaperFieldClaim]
    notes: list[str] = Field(default_factory=list)


class TaskAgentRunResult(TaskAgentStrictModel):
    run_id: str
    task_id: str
    document_id: str
    status: Literal["completed", "needs_review", "abstained", "failed"]
    compiled_task_status: str
    extracted_record_count: int
    model_ready_row_count: int
    extraction_path: str | None
    model_ready_rows_path: str | None
    review_items: list[str]
    abstention_reason: str | None
    model_mode: str
    model_id: str
    audit_log: list[dict[str, Any]]


def _write_json(path: Path, value: Any) -> None:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _model_attr(client: Any, name: str, fallback: str) -> str:
    value = getattr(client, name, fallback)
    return str(value() if callable(value) else value)


def _unit_key(value: str | None) -> str:
    return (
        str(value or "")
        .strip()
        .casefold()
        .replace("°", "deg")
        .replace("−", "-")
        .replace("·", "*")
    )


def _pint_unit_expression(value: str) -> str:
    unit = value.strip().replace("−", "-").replace("·", "*")
    compact = unit.casefold().replace(" ", "")
    temperature_rate_units = {
        "°c/min": "kelvin/minute",
        "degc/min": "kelvin/minute",
        "c/min": "kelvin/minute",
        "k/min": "kelvin/minute",
        "°c/s": "kelvin/second",
        "degc/s": "kelvin/second",
        "c/s": "kelvin/second",
        "k/s": "kelvin/second",
        "°c/h": "kelvin/hour",
        "degc/h": "kelvin/hour",
        "c/h": "kelvin/hour",
        "k/h": "kelvin/hour",
        "°cmin-1": "kelvin/minute",
        "degcmin-1": "kelvin/minute",
        "cmin-1": "kelvin/minute",
        "kmin-1": "kelvin/minute",
        "°cs-1": "kelvin/second",
        "degcs-1": "kelvin/second",
        "cs-1": "kelvin/second",
        "ks-1": "kelvin/second",
    }
    if compact in temperature_rate_units:
        return temperature_rate_units[compact]
    replacements = {
        "°C": "degC",
        "℃": "degC",
        "kWh": "kilowatt_hour",
        "MWh": "megawatt_hour",
    }
    for source, target in replacements.items():
        unit = unit.replace(source, target)
    unit = re.sub(
        r"\b([A-Za-z]+)\s*(?:\^)?-1\b",
        r"1/\1",
        unit,
    )
    return unit


def canonicalize_task_value(
    value: Any,
    source_unit: str | None,
    canonical_unit: str | None,
) -> tuple[Any | None, str | None]:
    if canonical_unit is None:
        return value, None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None, "canonical numeric field is not numeric"
    numeric = float(value)
    if not math.isfinite(numeric):
        return None, "canonical numeric field is not finite"
    source = _unit_key(source_unit)
    target = _unit_key(canonical_unit)
    if not source:
        return None, "source unit is missing"
    if source == target:
        return numeric, None
    if target == "fraction":
        compact_source = source.replace(".", "").replace(" ", "")
        if compact_source in {
            "%",
            "percent",
            "percentage",
            "wt%",
            "mass%",
            "vol%",
            "volume%",
            "mol%",
        }:
            return numeric / 100.0, None
        if source in {"fraction", "ratio", "1"}:
            return numeric, None
    if target == "degc":
        if source in {"c", "degc", "celsius"}:
            return numeric, None
        if source in {"k", "kelvin"}:
            return numeric - 273.15, None
        if source in {"f", "degf", "fahrenheit"}:
            return (numeric - 32.0) * 5.0 / 9.0, None
    if target == "h":
        if source in {"h", "hr", "hour", "hours"}:
            return numeric, None
        if source in {"min", "minute", "minutes"}:
            return numeric / 60.0, None
        if source in {"d", "day", "days"}:
            return numeric * 24.0, None
        if source in {"s", "sec", "second", "seconds"}:
            return numeric / 3600.0, None
    if target == "mpa":
        if source == "kpa":
            return numeric / 1000.0, None
        if source == "gpa":
            return numeric * 1000.0, None
    if target == "kwh":
        if source == "mj":
            return numeric / 3.6, None
        if source == "mwh":
            return numeric * 1000.0, None
    if target == "l/kg":
        compact = re.sub(r"\s+", "", source)
        if compact in {"l/kg", "ml/g"}:
            return numeric, None
        if compact == "ml/kg":
            return numeric / 1000.0, None
        if compact == "l/g":
            return numeric * 1000.0, None
    if target == "kg co2-eq":
        if source in {"kg co2-eq", "kg co2 eq", "kgco2e"}:
            return numeric, None
        if source in {"t co2-eq", "tonne co2-eq", "tco2e"}:
            return numeric * 1000.0, None
    try:
        source_expression = _pint_unit_expression(str(source_unit))
        target_expression = _pint_unit_expression(str(canonical_unit))
        converted = UNIT_REGISTRY.Quantity(
            numeric,
            source_expression,
        ).to(target_expression)
        return float(converted.magnitude), None
    except (
        pint.errors.DimensionalityError,
        pint.errors.OffsetUnitCalculusError,
        pint.errors.UndefinedUnitError,
        TypeError,
        ValueError,
    ):
        pass
    return None, f"cannot convert {source_unit!r} to {canonical_unit!r}"


def _read_development_corpus(paths: list[str | Path]) -> list[str]:
    texts: list[str] = []
    for raw_path in paths:
        path = Path(raw_path)
        if path.is_dir():
            candidates = sorted(
                item
                for item in path.rglob("*")
                if item.is_file()
                and item.suffix.casefold()
                in {".pdf", ".txt", ".md", ".text"}
            )
        else:
            candidates = [path]
        for candidate in candidates:
            texts.append(ingest_document(candidate).source_text)
    return texts


def _extractable_fields(compiled: CompiledTask) -> list[TaskField]:
    return [
        field
        for field in [*compiled.required_fields, *compiled.optional_fields]
        if field.role not in {"identity", "evidence"}
    ]


def _select_source_text(
    document: DocumentArtifact,
    fields: list[TaskField],
    *,
    max_chars: int,
) -> tuple[str, list[int]]:
    if document.char_count <= max_chars:
        return document.source_text, [
            page.page_number for page in document.pages
        ]
    field_aliases = {
        field.field_id: [
            alias.casefold()
            for alias in [field.label, *field.aliases]
            if alias.strip()
        ]
        for field in fields
    }
    scored: list[tuple[int, int, int, int, str]] = []
    for page in document.pages:
        normalized = page.text.casefold()
        per_field = {
            field.field_id: sum(
                normalized.count(alias)
                for alias in field_aliases[field.field_id]
            )
            for field in fields
        }
        target_score = sum(
            per_field[field.field_id]
            for field in fields
            if field.role == "target"
        )
        required_score = sum(
            per_field[field.field_id]
            for field in fields
            if field.required and field.role in {"material", "process"}
        )
        score = sum(per_field.values()) + 5 * target_score + 2 * required_score
        if any(
            heading in normalized
            for heading in (
                "materials and methods",
                "experimental methods",
                "experimental procedure",
                "methodology",
                "results and discussion",
            )
        ):
            score += 12
        reference_markers = normalized.count("[crossref]")
        numbered_entries = len(
            re.findall(r"(?m)^\s*\d+\.\s*$", page.text)
        )
        if reference_markers >= 3 or numbered_entries >= 4:
            score -= 1_000
        if page.page_number <= 2:
            score += 1
        scored.append(
            (
                score,
                target_score,
                required_score,
                page.page_number,
                page.text,
            )
        )
    by_target = sorted(
        scored,
        key=lambda item: (-item[1], -item[0], item[3]),
    )
    by_required = sorted(
        scored,
        key=lambda item: (-item[2], -item[0], item[3]),
    )
    by_overall = sorted(
        scored,
        key=lambda item: (-item[0], item[3]),
    )
    priority: list[tuple[int, int, int, int, str]] = []
    for collection, limit in ((by_target, 2), (by_required, 2)):
        added = 0
        for item in collection:
            if item[0] < 0 or item in priority:
                continue
            priority.append(item)
            added += 1
            if added >= limit:
                break
    priority.extend(item for item in by_overall if item not in priority)
    selected: list[tuple[int, str]] = []
    used = 0
    for _, _, _, page_number, text in priority:
        block = f"[PAGE {page_number}]\n{text}\n\n"
        if used + len(block) > max_chars:
            if not selected:
                allowance = max(
                    0,
                    max_chars - len(f"[PAGE {page_number}]\n"),
                )
                selected.append((page_number, text[:allowance]))
                used = max_chars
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


def _build_prompt(
    spec: TaskSpec,
    compiled: CompiledTask,
    document: DocumentArtifact,
    source_text: str,
) -> tuple[str, str]:
    fields = _extractable_fields(compiled)
    field_contract = [
        {
            "field_id": field.field_id,
            "label": field.label,
            "role": field.role,
            "required": field.required,
            "canonical_unit": field.canonical_unit,
            "aliases": field.aliases,
        }
        for field in fields
    ]
    system = (
        "You convert a scientific paper into records for one declared "
        "modelling task. Extract only values explicitly supported by the "
        "supplied source. Never infer, calculate, interpolate, or fill missing "
        "values. Create one record per independently reported experiment or "
        "scenario. Every reported field must include page, locator, quote, "
        "evidence type and source unit/basis. The quote must be one contiguous "
        "verbatim substring from the declared page: never paraphrase it and "
        "never insert ellipses. Use status not_reported when the "
        "paper does not state a value and needs_review when the wording or "
        "basis is ambiguous. Field names must come from the supplied contract. "
        "Return one flat field row per record and field; rows sharing a "
        "record_id belong to the same experiment or scenario."
    )
    user = (
        f"DOCUMENT_ID: {document.document_id}\n"
        f"TASK_ID: {spec.task_id}\n"
        f"SCIENTIFIC QUESTION: {spec.question}\n"
        f"TARGET: {spec.target.name} [{spec.target.unit}]\n"
        f"MODEL TYPE: {spec.model_type}\n"
        "FIELD CONTRACT:\n"
        f"{json.dumps(field_contract, ensure_ascii=False, indent=2)}\n\n"
        "Return flat task-paper field claims with the exact DOCUMENT_ID and "
        "TASK_ID. Do not return paper_id or evidence_locator as record fields; "
        "those are generated deterministically.\n\n"
        "SOURCE:\n"
        f"{source_text}"
    )
    return system, user


def _task_paper_field_claim_schema() -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "document_id": {"type": "string"},
            "task_id": {"type": "string"},
            "fields": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "record_id": {"type": "string"},
                        "name": {"type": "string"},
                        "value": {
                            "type": [
                                "number",
                                "integer",
                                "string",
                                "boolean",
                                "null",
                            ]
                        },
                        "unit": {"type": ["string", "null"]},
                        "basis": {"type": ["string", "null"]},
                        "status": {
                            "type": "string",
                            "enum": [
                                "reported",
                                "not_reported",
                                "needs_review",
                            ],
                        },
                        "page": {"type": ["integer", "null"]},
                        "locator": {"type": "string"},
                        "table_or_figure": {
                            "type": ["string", "null"],
                        },
                        "quote": {"type": "string"},
                        "evidence_type": {
                            "type": "string",
                            "enum": [
                                "text",
                                "table",
                                "figure",
                                "figure_digitized",
                                "supplement",
                            ],
                        },
                    },
                    "required": [
                        "record_id",
                        "name",
                        "value",
                        "unit",
                        "basis",
                        "status",
                        "page",
                        "locator",
                        "table_or_figure",
                        "quote",
                        "evidence_type",
                    ],
                    "additionalProperties": False,
                },
            },
            "notes": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
        "required": ["document_id", "task_id", "fields", "notes"],
        "additionalProperties": False,
    }


def _inflate_task_paper_extraction(raw: dict[str, Any]) -> TaskPaperExtraction:
    # Retain compatibility with deterministic test clients and old runtime
    # artifacts while using a flat provider-facing schema for reliable calls.
    if "records" in raw:
        return TaskPaperExtraction.model_validate(raw)
    batch = TaskPaperFieldClaimBatch.model_validate(raw)
    record_order: list[str] = []
    grouped: dict[str, list[dict[str, Any]]] = {}
    for claim in batch.fields:
        if claim.record_id not in grouped:
            record_order.append(claim.record_id)
            grouped[claim.record_id] = []
        grouped[claim.record_id].append(
            {
                "name": claim.name,
                "value": claim.value,
                "unit": claim.unit,
                "basis": claim.basis,
                "status": claim.status,
                "evidence": {
                    "page": claim.page,
                    "locator": claim.locator,
                    "table_or_figure": claim.table_or_figure,
                    "quote": claim.quote,
                    "evidence_type": claim.evidence_type,
                    "verified": False,
                    "verification_note": None,
                },
            }
        )
    return TaskPaperExtraction.model_validate(
        {
            "document_id": batch.document_id,
            "task_id": batch.task_id,
            "records": [
                {
                    "record_id": record_id,
                    "fields": grouped[record_id],
                }
                for record_id in record_order
            ],
            "notes": batch.notes,
        }
    )


def _verify_extraction(
    extraction: TaskPaperExtraction,
    document: DocumentArtifact,
    allowed_fields: set[str],
) -> list[str]:
    review_items: list[str] = []
    for record in extraction.records:
        seen: set[str] = set()
        for datum in record.fields:
            if datum.name not in allowed_fields:
                raise ValueError(
                    f"field outside compiled task schema: {datum.name}"
                )
            if datum.name in seen:
                raise ValueError(
                    f"duplicate field in {record.record_id}: {datum.name}"
                )
            seen.add(datum.name)
            if datum.status != "reported":
                if datum.status == "needs_review":
                    review_items.append(
                        f"{record.record_id}.{datum.name}: model needs_review"
                    )
                continue
            verified, note = verify_quote(
                document,
                page=datum.evidence.page,
                quote=datum.evidence.quote,
            )
            datum.evidence.verified = verified
            datum.evidence.verification_note = note
            if not verified:
                review_items.append(
                    f"{record.record_id}.{datum.name}: unverified quote ({note})"
                )
    return review_items


def _compile_model_rows(
    extraction: TaskPaperExtraction,
    compiled: CompiledTask,
) -> tuple[list[dict[str, Any]], list[str]]:
    required = {
        field.field_id
        for field in _extractable_fields(compiled)
        if field.required
    }
    target_fields = {
        field.field_id
        for field in _extractable_fields(compiled)
        if field.role == "target"
    }
    field_specs = {
        field.field_id: field for field in _extractable_fields(compiled)
    }
    rows: list[dict[str, Any]] = []
    review_items: list[str] = []
    for record in extraction.records:
        field_map = record.field_map()
        accepted: dict[str, Any] = {
            "paper_id": extraction.document_id,
            "record_id": record.record_id,
        }
        missing: list[str] = []
        for field_id in required:
            datum = field_map.get(field_id)
            if (
                datum is None
                or datum.status != "reported"
                or datum.value is None
                or not datum.evidence.verified
            ):
                missing.append(field_id)
                continue
            field_spec = field_specs[field_id]
            canonical_value, unit_error = canonicalize_task_value(
                datum.value,
                datum.unit,
                field_spec.canonical_unit,
            )
            if unit_error:
                missing.append(field_id)
                review_items.append(
                    f"{record.record_id}.{field_id}: {unit_error}"
                )
        if missing:
            review_items.append(
                f"{record.record_id}: missing or unsupported required fields "
                + ", ".join(sorted(missing))
            )
            continue
        for field_id, datum in field_map.items():
            if (
                datum.status == "reported"
                and datum.value is not None
                and datum.evidence.verified
            ):
                field_spec = field_specs[field_id]
                canonical_value, unit_error = canonicalize_task_value(
                    datum.value,
                    datum.unit,
                    field_spec.canonical_unit,
                )
                if unit_error:
                    review_items.append(
                        f"{record.record_id}.{field_id}: {unit_error}"
                    )
                    continue
                accepted[field_id] = canonical_value
                accepted[f"{field_id}__unit"] = (
                    field_spec.canonical_unit or datum.unit
                )
                accepted[f"{field_id}__source_value"] = datum.value
                accepted[f"{field_id}__source_unit"] = datum.unit
                accepted[f"{field_id}__basis"] = datum.basis
                accepted[f"{field_id}__evidence"] = {
                    "page": datum.evidence.page,
                    "locator": datum.evidence.locator,
                    "table_or_figure": datum.evidence.table_or_figure,
                    "quote": datum.evidence.quote,
                }
        if not target_fields.intersection(accepted):
            review_items.append(
                f"{record.record_id}: no verified target value"
            )
            continue
        rows.append(accepted)
    return rows, review_items


def run_task_conditioned_agent(
    input_path: str | Path,
    task_path: str | Path,
    output_dir: str | Path,
    *,
    development_corpus_paths: list[str | Path] | None = None,
    compiled_task_path: str | Path | None = None,
    client: LLMClient | Any | None = None,
    max_retries: int = 2,
    max_source_chars: int = 120_000,
) -> TaskAgentRunResult:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    audit: list[dict[str, Any]] = []
    spec = load_task_spec(task_path)
    if compiled_task_path is not None:
        compiled = CompiledTask.model_validate(
            json.loads(
                Path(compiled_task_path).read_text(encoding="utf-8")
            )
        )
        if compiled.task_id != spec.task_id:
            raise ValueError(
                "compiled task does not match the supplied task specification"
            )
        development_texts: list[str] = []
        compiled_source = "frozen_compiled_task"
    else:
        development_texts = _read_development_corpus(
            list(development_corpus_paths or [])
        )
        compiled = compile_task_spec(spec, corpus_texts=development_texts)
        compiled_source = "runtime_compilation"
    document = ingest_document(input_path)
    _write_json(output / "task_spec.json", spec)
    _write_json(output / "compiled_task.json", compiled)
    _write_json(output / "document.json", document)
    audit.append(
        {
            "event": "compile_task",
            "task_id": spec.task_id,
            "task_spec_hash": compiled.task_spec_hash,
            "schema_hash": compiled.schema_hash,
            "compiled_task_status": compiled.status,
            "compiled_task_source": compiled_source,
            "development_document_count": len(development_texts),
        }
    )
    model_client = client or LLMClient()
    model_mode = _model_attr(model_client, "mode", "custom_client")
    model_id = _model_attr(model_client, "model", "custom_model")
    run_id = f"task_run_{uuid.uuid4().hex[:16]}"

    available = getattr(model_client, "available", True)
    if callable(available):
        available = available()
    if not available:
        result = TaskAgentRunResult(
            run_id=run_id,
            task_id=spec.task_id,
            document_id=document.document_id,
            status="abstained",
            compiled_task_status=compiled.status,
            extracted_record_count=0,
            model_ready_row_count=0,
            extraction_path=None,
            model_ready_rows_path=None,
            review_items=["authenticated model client required"],
            abstention_reason="model_unavailable",
            model_mode=model_mode,
            model_id=model_id,
            audit_log=audit,
        )
        _write_json(output / "task_run_result.json", result)
        return result

    fields = _extractable_fields(compiled)
    source_text, pages = _select_source_text(
        document,
        fields,
        max_chars=max_source_chars,
    )
    audit.append(
        {
            "event": "select_source_pages",
            "selected_pages": pages,
            "selected_chars": len(source_text),
        }
    )
    system, user = _build_prompt(spec, compiled, document, source_text)
    extraction: TaskPaperExtraction | None = None
    evidence_reviews: list[str] = []
    errors: list[str] = []
    allowed_fields = {field.field_id for field in fields}
    required_fields = {
        field.field_id for field in fields if field.required
    }
    target_fields = {
        field.field_id for field in fields if field.role == "target"
    }
    best_candidate: TaskPaperExtraction | None = None
    best_reviews: list[str] = []
    best_score: tuple[int, int, int] | None = None
    for attempt in range(1, max_retries + 2):
        try:
            raw = model_client.chat_json_schema(
                system,
                user,
                _task_paper_field_claim_schema(),
                schema_name="task_paper_extraction",
            )
            candidate = _inflate_task_paper_extraction(raw)
            if candidate.document_id != document.document_id:
                raise ValueError("document_id does not match input")
            if candidate.task_id != spec.task_id:
                raise ValueError("task_id does not match task specification")
            evidence_reviews = _verify_extraction(
                candidate, document, allowed_fields
            )
            complete_records = 0
            verified_required = 0
            reported_targets = 0
            critical_unverified: list[str] = []
            for record in candidate.records:
                field_map = record.field_map()
                record_complete = True
                for field_id in required_fields:
                    datum = field_map.get(field_id)
                    if (
                        datum is not None
                        and datum.status == "reported"
                        and datum.evidence.verified
                    ):
                        verified_required += 1
                    else:
                        record_complete = False
                    if (
                        datum is not None
                        and datum.status == "reported"
                        and not datum.evidence.verified
                    ):
                        critical_unverified.append(
                            f"{record.record_id}.{field_id}"
                        )
                if record_complete:
                    complete_records += 1
                for target_id in target_fields:
                    datum = field_map.get(target_id)
                    if (
                        datum is not None
                        and datum.status == "reported"
                        and datum.evidence.verified
                    ):
                        reported_targets += 1
            score = (
                complete_records,
                reported_targets,
                verified_required - len(evidence_reviews),
            )
            if best_score is None or score > best_score:
                best_candidate = candidate
                best_reviews = list(evidence_reviews)
                best_score = score
            audit.append(
                {
                    "event": "extract",
                    "attempt": attempt,
                    "records": len(candidate.records),
                    "evidence_review_items": len(evidence_reviews),
                    "verified_complete_records": complete_records,
                    "verified_reported_targets": reported_targets,
                }
            )
            retry_for_evidence = bool(critical_unverified)
            retry_for_missing_target = (
                bool(candidate.records) and reported_targets == 0
            )
            if (
                (retry_for_evidence or retry_for_missing_target)
                and attempt < max_retries + 1
            ):
                user += (
                    "\n\nEVIDENCE REPAIR REQUIRED. The previous answer used "
                    "unverifiable evidence or did not return a verified "
                    "reported target. Re-read only the supplied pages. Every "
                    "reported quote must be copied as one exact contiguous "
                    "substring from its declared page, with no paraphrase and "
                    "no ellipsis. If an exact supporting substring is absent, "
                    "set that field to needs_review or not_reported. Critical "
                    "unverified fields: "
                    + ", ".join(critical_unverified[:30])
                )
                continue
            extraction = best_candidate or candidate
            evidence_reviews = (
                best_reviews if best_candidate is not None else evidence_reviews
            )
            break
        except (ValidationError, ValueError, RuntimeError) as exc:
            errors.append(f"attempt {attempt}: {type(exc).__name__}: {exc}")
            audit.append(
                {
                    "event": "extract_error",
                    "attempt": attempt,
                    "error": str(exc)[:1200],
                }
            )
            user += (
                "\n\nRETRY: Return exactly the declared schema, task_id and "
                "document_id. Remove fields outside the FIELD CONTRACT."
            )
    if extraction is None and best_candidate is not None:
        extraction = best_candidate
        evidence_reviews = best_reviews
        audit.append(
            {
                "event": "select_best_extraction_attempt",
                "score": list(best_score or (0, 0, 0)),
            }
        )
    if extraction is None:
        result = TaskAgentRunResult(
            run_id=run_id,
            task_id=spec.task_id,
            document_id=document.document_id,
            status="failed",
            compiled_task_status=compiled.status,
            extracted_record_count=0,
            model_ready_row_count=0,
            extraction_path=None,
            model_ready_rows_path=None,
            review_items=errors,
            abstention_reason="structured_extraction_failed",
            model_mode=model_mode,
            model_id=model_id,
            audit_log=audit,
        )
        _write_json(output / "task_run_result.json", result)
        return result

    extraction_path = output / "task_extraction.json"
    _write_json(extraction_path, extraction)
    rows, row_reviews = _compile_model_rows(extraction, compiled)
    rows_path = output / "model_ready_rows.json"
    _write_json(rows_path, rows)
    review_items = [
        *compiled.review_items,
        *evidence_reviews,
        *row_reviews,
    ]
    if not extraction.records:
        status = "abstained"
        reason = "no_task_records_found"
    elif not rows:
        status = "abstained"
        reason = "no_verified_model_ready_rows"
    elif review_items or compiled.status != "pilot_ready":
        status = "needs_review"
        reason = None
    else:
        status = "completed"
        reason = None
    audit.append(
        {
            "event": "compile_model_rows",
            "extracted_record_count": len(extraction.records),
            "model_ready_row_count": len(rows),
            "status": status,
        }
    )
    result = TaskAgentRunResult(
        run_id=run_id,
        task_id=spec.task_id,
        document_id=document.document_id,
        status=status,
        compiled_task_status=compiled.status,
        extracted_record_count=len(extraction.records),
        model_ready_row_count=len(rows),
        extraction_path=str(extraction_path),
        model_ready_rows_path=str(rows_path),
        review_items=review_items,
        abstention_reason=reason,
        model_mode=model_mode,
        model_id=model_id,
        audit_log=audit,
    )
    _write_json(output / "task_run_result.json", result)
    return result
