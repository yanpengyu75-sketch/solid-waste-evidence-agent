from __future__ import annotations

from collections import Counter
import json
import re
import uuid
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .evidence_readiness import (
    ClaimReadinessInput,
    EvidenceAnchor,
    EvidenceLinkedCondition,
    ReportedOutcome,
    TextClaimComponent,
    assess_claim_readiness,
)
from .generic_schema import DocumentArtifact
from .ingest import ingest_document, locate_quote
from .llm_client import LLMClient


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RawEvidence(StrictModel):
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


class RawTextComponent(StrictModel):
    value: str | None
    status: Literal["reported", "not_reported", "needs_review"]
    evidence: RawEvidence


class RawCondition(StrictModel):
    name: str
    value: float | int | str | bool | None
    unit: str | None
    basis: str | None
    status: Literal["reported", "not_reported", "needs_review"]
    evidence: RawEvidence


class RawCurvePoint(StrictModel):
    x: float
    y: float


class RawOptimumParameter(StrictModel):
    name: str
    value: float | int | str
    unit: str | None


class RawQuantitativeClaim(StrictModel):
    claim_id: str
    comparative: bool
    claim_text: RawTextComponent
    material_or_waste_stream: RawTextComponent
    valorization_route: RawTextComponent
    outcome_kind: Literal[
        "scalar",
        "range",
        "replicates",
        "curve",
        "ranking",
        "optimum",
    ]
    outcome_values: list[float | int | str]
    curve_points: list[RawCurvePoint]
    ranking_items: list[str]
    optimum_parameters: list[RawOptimumParameter]
    outcome_unit_or_type: str | None
    outcome_basis: str | None
    outcome_evidence: RawEvidence
    conditions_status: Literal[
        "reported",
        "not_applicable",
        "not_reported",
        "needs_review",
    ]
    reported_conditions: list[RawCondition]
    comparator: RawTextComponent
    reconstruction_reference: Literal[
        "none",
        "reported_equation",
        "reported_table",
        "publisher_dataset",
        "author_dataset",
        "author_code",
        "machine_readable_table_verified_against_pdf",
        "single_expert_verified_anchor",
    ]
    required_reconstruction_inputs_complete: bool | None
    boundary_status: Literal[
        "reported",
        "not_applicable",
        "not_reported",
        "needs_review",
    ]
    uncertainty_status: Literal[
        "reported",
        "not_applicable",
        "not_reported",
        "needs_review",
    ]
    available_stressors: list[str]
    unresolved_conflicts: list[str]


class RawClaimBatch(StrictModel):
    document_id: str
    claims: list[RawQuantitativeClaim]
    notes: list[str] = Field(default_factory=list)


class ClaimAgentRunResult(StrictModel):
    run_id: str
    document_id: str
    status: Literal["completed", "needs_review", "abstained", "failed"]
    extracted_claim_count: int
    evidence_verified_claim_count: int
    accepted_reconstruction_count: int
    decision_stress_test_ready_count: int
    readiness_counts: dict[str, int]
    review_items: list[str]
    abstention_reason: str | None
    model_mode: str
    model_id: str
    scientific_question: str | None = None
    max_claims: int = 5
    claims_path: str | None
    readiness_path: str | None
    audit_log: list[dict[str, Any]]


def _model_attr(client: Any, name: str, fallback: str) -> str:
    value = getattr(client, name, fallback)
    return str(value() if callable(value) else value)


def _write_json(path: Path, value: Any) -> None:
    if hasattr(value, "model_dump"):
        value = value.model_dump(mode="json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(value, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _claim_batch_schema() -> dict[str, Any]:
    evidence = {
        "type": "object",
        "properties": {
            "page": {"type": ["integer", "null"]},
            "locator": {"type": "string"},
            "table_or_figure": {"type": ["string", "null"]},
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
            "page",
            "locator",
            "table_or_figure",
            "quote",
            "evidence_type",
        ],
        "additionalProperties": False,
    }
    text_component = {
        "type": "object",
        "properties": {
            "value": {"type": ["string", "null"]},
            "status": {
                "type": "string",
                "enum": ["reported", "not_reported", "needs_review"],
            },
            "evidence": evidence,
        },
        "required": ["value", "status", "evidence"],
        "additionalProperties": False,
    }
    condition = {
        "type": "object",
        "properties": {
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
                "enum": ["reported", "not_reported", "needs_review"],
            },
            "evidence": evidence,
        },
        "required": [
            "name",
            "value",
            "unit",
            "basis",
            "status",
            "evidence",
        ],
        "additionalProperties": False,
    }
    claim = {
        "type": "object",
        "properties": {
            "claim_id": {"type": "string"},
            "comparative": {"type": "boolean"},
            "claim_text": text_component,
            "material_or_waste_stream": text_component,
            "valorization_route": text_component,
            "outcome_kind": {
                "type": "string",
                "enum": [
                    "scalar",
                    "range",
                    "replicates",
                    "curve",
                    "ranking",
                    "optimum",
                ],
            },
            "outcome_values": {
                "type": "array",
                "items": {
                    "type": ["number", "integer", "string"],
                },
            },
            "curve_points": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "x": {"type": "number"},
                        "y": {"type": "number"},
                    },
                    "required": ["x", "y"],
                    "additionalProperties": False,
                },
            },
            "ranking_items": {
                "type": "array",
                "items": {"type": "string"},
            },
            "optimum_parameters": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "value": {
                            "type": ["number", "integer", "string"],
                        },
                        "unit": {"type": ["string", "null"]},
                    },
                    "required": ["name", "value", "unit"],
                    "additionalProperties": False,
                },
            },
            "outcome_unit_or_type": {"type": ["string", "null"]},
            "outcome_basis": {"type": ["string", "null"]},
            "outcome_evidence": evidence,
            "conditions_status": {
                "type": "string",
                "enum": [
                    "reported",
                    "not_applicable",
                    "not_reported",
                    "needs_review",
                ],
            },
            "reported_conditions": {
                "type": "array",
                "items": condition,
            },
            "comparator": text_component,
            "reconstruction_reference": {
                "type": "string",
                "enum": [
                    "none",
                    "reported_equation",
                    "reported_table",
                    "publisher_dataset",
                    "author_dataset",
                    "author_code",
                    "machine_readable_table_verified_against_pdf",
                    "single_expert_verified_anchor",
                ],
            },
            "required_reconstruction_inputs_complete": {
                "type": ["boolean", "null"],
            },
            "boundary_status": {
                "type": "string",
                "enum": [
                    "reported",
                    "not_applicable",
                    "not_reported",
                    "needs_review",
                ],
            },
            "uncertainty_status": {
                "type": "string",
                "enum": [
                    "reported",
                    "not_applicable",
                    "not_reported",
                    "needs_review",
                ],
            },
            "available_stressors": {
                "type": "array",
                "items": {"type": "string"},
            },
            "unresolved_conflicts": {
                "type": "array",
                "items": {"type": "string"},
            },
        },
        "required": [
            "claim_id",
            "comparative",
            "claim_text",
            "material_or_waste_stream",
            "valorization_route",
            "outcome_kind",
            "outcome_values",
            "curve_points",
            "ranking_items",
            "optimum_parameters",
            "outcome_unit_or_type",
            "outcome_basis",
            "outcome_evidence",
            "conditions_status",
            "reported_conditions",
            "comparator",
            "reconstruction_reference",
            "required_reconstruction_inputs_complete",
            "boundary_status",
            "uncertainty_status",
            "available_stressors",
            "unresolved_conflicts",
        ],
        "additionalProperties": False,
    }
    return {
        "type": "object",
        "properties": {
            "document_id": {"type": "string"},
            "claims": {"type": "array", "items": claim},
            "notes": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["document_id", "claims", "notes"],
        "additionalProperties": False,
    }


def _select_source_text(
    document: DocumentArtifact,
    *,
    max_chars: int,
    scientific_question: str | None = None,
) -> tuple[str, list[int]]:
    if document.char_count <= max_chars:
        return document.source_text, [
            page.page_number for page in document.pages
        ]
    keywords = {
        "results": 5,
        "conclusion": 5,
        "yield": 5,
        "recovery": 5,
        "efficiency": 4,
        "strength": 4,
        "emission": 4,
        "environmental": 3,
        "cost": 3,
        "optimum": 5,
        "optimal": 5,
        "maximum": 3,
        "minimum": 3,
        "table": 3,
        "figure": 2,
        "equation": 3,
        "compared with": 3,
        "relative to": 3,
    }
    if scientific_question:
        for token in re.findall(
            r"[A-Za-z0-9][A-Za-z0-9_+\-]{2,}",
            scientific_question.casefold(),
        ):
            if len(token) >= 4:
                keywords[token] = max(keywords.get(token, 0), 4)
    scored: list[tuple[int, int, str]] = []
    for page in document.pages:
        normalized = page.text.casefold()
        score = sum(
            weight * normalized.count(keyword)
            for keyword, weight in keywords.items()
        )
        score += min(len(re.findall(r"\d+(?:\.\d+)?\s*%", page.text)), 8)
        if page.page_number == 1:
            score += 15
        if "references" in normalized[:300]:
            score -= 1_000
        scored.append((score, page.page_number, page.text))
    selected: list[tuple[int, str]] = []
    used = 0
    for _, page_number, text in sorted(
        scored,
        key=lambda item: (-item[0], item[1]),
    ):
        block = f"[PAGE {page_number}]\n{text}\n\n"
        if used + len(block) > max_chars:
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
    document: DocumentArtifact,
    source_text: str,
    *,
    scientific_question: str | None = None,
    max_claims: int = 5,
) -> tuple[str, str]:
    selection_instruction = (
        "Select claims directly relevant to the supplied scientific question "
        "before considering other results. Do not return unrelated claims. "
        if scientific_question
        else "Select the claims the authors present as their main results. "
    )
    system = (
        "You extract the main quantitative or comparative scientific claims "
        "from a solid-waste valorization paper. The schema is process "
        f"independent. Return at most {max_claims} claims that the authors "
        "themselves report as a result, curve, ranking or optimum. "
        f"{selection_instruction}"
        "Do not extract "
        "background statements or values quoted only from cited literature. "
        "Do not calculate, average, scalarize ranges, or select one replicate. "
        "A range must contain exactly two numeric endpoints. If one sentence "
        "reports two different ranges for two materials or comparisons, emit "
        "two claims rather than placing two range strings in one claim. If one "
        "sentence reports different metrics, elements, products or units, "
        "emit separate scalar or range claims for each one. Use replicates "
        "only for repeated measurements of the same metric under the same "
        "condition, unit and basis; conversion plus selectivity, yield plus "
        "purity, or two different products are not replicates. If a "
        "sentence reports an optimum objective value plus its operating "
        "conditions, emit a scalar or range claim for the objective value and "
        "optionally a separate optimum claim for the parameter set. "
        "If the scientific question asks for yield, recovery, conversion, "
        "emission, cost or another objective metric, never hide that objective "
        "value inside an optimum claim: represent the objective as scalar, "
        "range, replicates, curve or ranking and store operating settings as "
        "reported_conditions. "
        "Represent scalar, range, replicates, curve, ranking and optimum "
        "faithfully in the corresponding schema fields. For scalar, range and "
        "replicates use outcome_values. For curve use curve_points. For "
        "ranking use ranking_items. For optimum use optimum_parameters. Every "
        "reported component must use a contiguous verbatim quote from one "
        "declared page. Never paraphrase a quote or use ellipses. Use null or "
        "not_reported when a unit, basis, condition, comparator, boundary or "
        "uncertainty is absent. Do not infer a dry basis, functional unit or "
        "denominator. required_reconstruction_inputs_complete is true only "
        "when the supplied source contains enough information to independently "
        "recalculate or rerun the reported result. Set available_stressors "
        "only for variables explicitly reported in the supplied source."
    )
    question_line = (
        f"SCIENTIFIC_QUESTION: {scientific_question}\n"
        if scientific_question
        else ""
    )
    user = (
        f"DOCUMENT_ID: {document.document_id}\n"
        f"{question_line}"
        "Extract process-independent quantitative claim records from the "
        "following source. claim_id values must be claim_01, claim_02 and so "
        "on in source importance order.\n\nSOURCE:\n"
        f"{source_text}"
    )
    return system, user


def _verify_raw_evidence(
    raw: RawEvidence,
    document: DocumentArtifact,
) -> EvidenceAnchor:
    verified, note, matched_page = locate_quote(
        document,
        page=raw.page,
        quote=raw.quote,
    )
    return EvidenceAnchor(
        page=matched_page,
        locator=raw.locator,
        table_or_figure=raw.table_or_figure,
        quote=raw.quote,
        verified=verified,
        verification_note=note,
    )


def _text_component(
    raw: RawTextComponent,
    document: DocumentArtifact,
) -> TextClaimComponent:
    return TextClaimComponent(
        value=raw.value,
        status=raw.status,
        evidence=_verify_raw_evidence(raw.evidence, document),
    )


def _outcome_values(raw: RawQuantitativeClaim) -> list[Any]:
    if raw.outcome_kind in {"scalar", "range", "replicates"}:
        return list(raw.outcome_values)
    if raw.outcome_kind == "curve":
        return [
            {"x": point.x, "y": point.y}
            for point in raw.curve_points
        ]
    if raw.outcome_kind == "ranking":
        return list(raw.ranking_items)
    return [
        {
            "name": parameter.name,
            "value": parameter.value,
            "unit": parameter.unit,
        }
        for parameter in raw.optimum_parameters
    ]


def _inflate_claim(
    raw: RawQuantitativeClaim,
    document: DocumentArtifact,
) -> ClaimReadinessInput:
    outcome_evidence = _verify_raw_evidence(
        raw.outcome_evidence,
        document,
    )
    claim_text = _text_component(raw.claim_text, document)
    if (
        claim_text.status == "reported"
        and not claim_text.evidence.verified
        and outcome_evidence.verified
    ):
        claim_text.evidence = outcome_evidence.model_copy(deep=True)
        claim_text.evidence.verification_note = (
            "claim summary linked to the independently verified outcome quote"
        )
    conditions = [
        EvidenceLinkedCondition(
            name=item.name,
            value=item.value,
            unit=item.unit,
            basis=item.basis,
            evidence=_verify_raw_evidence(item.evidence, document),
        )
        for item in raw.reported_conditions
        if item.status == "reported"
    ]
    comparator = _text_component(raw.comparator, document)
    return ClaimReadinessInput(
        claim_id=raw.claim_id,
        comparative=raw.comparative,
        claim_text=claim_text,
        material_or_waste_stream=_text_component(
            raw.material_or_waste_stream,
            document,
        ),
        valorization_route=_text_component(
            raw.valorization_route,
            document,
        ),
        reported_outcome=ReportedOutcome(
            kind=raw.outcome_kind,
            values=_outcome_values(raw),
            unit_or_type=raw.outcome_unit_or_type,
            basis=raw.outcome_basis,
            evidence=outcome_evidence,
        ),
        conditions_status=raw.conditions_status,
        reported_conditions=conditions,
        comparator=comparator,
        reconstruction_reference=raw.reconstruction_reference,
        required_reconstruction_inputs_complete=(
            raw.required_reconstruction_inputs_complete
        ),
        boundary_status=raw.boundary_status,
        uncertainty_status=raw.uncertainty_status,
        available_stressors=raw.available_stressors,
        unresolved_conflicts=raw.unresolved_conflicts,
    )


def _claim_review_items(claim: ClaimReadinessInput) -> list[str]:
    items: list[str] = []
    components = {
        "claim_text": claim.claim_text,
        "material_or_waste_stream": claim.material_or_waste_stream,
        "valorization_route": claim.valorization_route,
        "comparator": claim.comparator,
    }
    for name, component in components.items():
        if (
            component is not None
            and component.status == "reported"
            and not component.evidence.verified
        ):
            items.append(
                f"{claim.claim_id}.{name}: unverified quote"
            )
    if (
        claim.reported_outcome is not None
        and not claim.reported_outcome.evidence.verified
    ):
        items.append(
            f"{claim.claim_id}.reported_outcome: unverified quote"
        )
    for condition in claim.reported_conditions:
        if not condition.evidence.verified:
            items.append(
                f"{claim.claim_id}.condition.{condition.name}: "
                "unverified quote"
            )
    items.extend(
        f"{claim.claim_id}.conflict: {item}"
        for item in claim.unresolved_conflicts
    )
    return items


def _quality_score(claims: list[ClaimReadinessInput]) -> int:
    score = 0
    for claim in claims:
        score += 10 * int(
            claim.reported_outcome is not None
            and claim.reported_outcome.evidence.verified
        )
        score += 3 * int(claim.claim_text.evidence.verified)
        score += int(claim.material_or_waste_stream.evidence.verified)
        score += int(claim.valorization_route.evidence.verified)
        score += sum(
            int(condition.evidence.verified)
            for condition in claim.reported_conditions
        )
    return score


def run_claim_readiness_agent(
    input_path: str | Path,
    output_dir: str | Path,
    *,
    client: LLMClient | Any | None = None,
    max_retries: int = 1,
    max_source_chars: int = 50_000,
    scientific_question: str | None = None,
    max_claims: int = 5,
) -> ClaimAgentRunResult:
    max_claims = max(1, min(int(max_claims), 20))
    scientific_question = (
        scientific_question.strip()
        if scientific_question and scientific_question.strip()
        else None
    )
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    document = ingest_document(input_path)
    _write_json(output / "document.json", document)
    model_client = client or LLMClient()
    model_mode = _model_attr(model_client, "mode", "custom_client")
    model_id = _model_attr(model_client, "model", "custom_model")
    run_id = f"claim_run_{uuid.uuid4().hex[:16]}"
    audit: list[dict[str, Any]] = [
        {
            "event": "ingest",
            "document_id": document.document_id,
            "sha256": document.sha256,
            "pages": len(document.pages),
            "char_count": document.char_count,
        }
    ]

    if document.scanned_pdf_suspected:
        result = ClaimAgentRunResult(
            run_id=run_id,
            document_id=document.document_id,
            status="abstained",
            extracted_claim_count=0,
            evidence_verified_claim_count=0,
            accepted_reconstruction_count=0,
            decision_stress_test_ready_count=0,
            readiness_counts={},
            review_items=["OCR required"],
            abstention_reason="scanned_pdf_without_ocr",
            model_mode=model_mode,
            model_id=model_id,
            scientific_question=scientific_question,
            max_claims=max_claims,
            claims_path=None,
            readiness_path=None,
            audit_log=audit,
        )
        _write_json(output / "claim_run_result.json", result)
        return result

    available = getattr(model_client, "available", True)
    if callable(available):
        available = available()
    if not available:
        result = ClaimAgentRunResult(
            run_id=run_id,
            document_id=document.document_id,
            status="abstained",
            extracted_claim_count=0,
            evidence_verified_claim_count=0,
            accepted_reconstruction_count=0,
            decision_stress_test_ready_count=0,
            readiness_counts={},
            review_items=["authenticated model required"],
            abstention_reason="model_unavailable",
            model_mode=model_mode,
            model_id=model_id,
            scientific_question=scientific_question,
            max_claims=max_claims,
            claims_path=None,
            readiness_path=None,
            audit_log=audit,
        )
        _write_json(output / "claim_run_result.json", result)
        return result

    source_text, selected_pages = _select_source_text(
        document,
        max_chars=max(4_000, max_source_chars),
        scientific_question=scientific_question,
    )
    audit.append(
        {
            "event": "select_source_pages",
            "selected_pages": selected_pages,
            "selected_chars": len(source_text),
            "scientific_question": scientific_question,
            "max_claims": max_claims,
        }
    )
    system, user = _build_prompt(
        document,
        source_text,
        scientific_question=scientific_question,
        max_claims=max_claims,
    )

    best_claims: list[ClaimReadinessInput] | None = None
    best_notes: list[str] = []
    best_score = -1
    errors: list[str] = []
    for attempt in range(1, max_retries + 2):
        try:
            raw = model_client.chat_json_schema(
                system,
                user,
                _claim_batch_schema(),
                schema_name="quantitative_claim_batch",
                temperature=0.0,
            )
            batch = RawClaimBatch.model_validate(raw)
            if batch.document_id != document.document_id:
                raise ValueError(
                    "model returned a different document_id"
                )
            claims: list[ClaimReadinessInput] = []
            dropped_claims: list[dict[str, str]] = []
            for item in batch.claims:
                try:
                    claims.append(_inflate_claim(item, document))
                except (ValidationError, ValueError) as exc:
                    dropped_claims.append(
                        {
                            "claim_id": item.claim_id,
                            "error": str(exc),
                        }
                    )
            score = _quality_score(claims)
            audit.append(
                {
                    "event": "extract_claims",
                    "attempt": attempt,
                    "claim_count": len(claims),
                    "dropped_claims": dropped_claims,
                    "quality_score": score,
                }
            )
            if score > best_score:
                best_claims = claims
                best_notes = batch.notes
                best_score = score
            if claims and all(
                claim.reported_outcome is not None
                and claim.reported_outcome.evidence.verified
                and claim.claim_text.evidence.verified
                for claim in claims
            ):
                break
        except (
            RuntimeError,
            ValidationError,
            ValueError,
        ) as exc:
            errors.append(str(exc))
            audit.append(
                {
                    "event": "extract_claims_failed",
                    "attempt": attempt,
                    "error": str(exc),
                }
            )

    if best_claims is None:
        result = ClaimAgentRunResult(
            run_id=run_id,
            document_id=document.document_id,
            status="failed",
            extracted_claim_count=0,
            evidence_verified_claim_count=0,
            accepted_reconstruction_count=0,
            decision_stress_test_ready_count=0,
            readiness_counts={},
            review_items=errors,
            abstention_reason=None,
            model_mode=model_mode,
            model_id=model_id,
            scientific_question=scientific_question,
            max_claims=max_claims,
            claims_path=None,
            readiness_path=None,
            audit_log=audit,
        )
        _write_json(output / "claim_run_result.json", result)
        return result

    claims_path = output / "claim_extraction.json"
    readiness_path = output / "readiness_results.json"
    _write_json(
        claims_path,
        {
            "document_id": document.document_id,
            "claims": [
                item.model_dump(mode="json")
                for item in best_claims
            ],
            "notes": best_notes,
        },
    )
    readiness_results = [
        assess_claim_readiness(item)
        for item in best_claims
    ]
    _write_json(
        readiness_path,
        [
            item.model_dump(mode="json")
            for item in readiness_results
        ],
    )
    review_items = [
        item
        for claim in best_claims
        for item in _claim_review_items(claim)
    ]
    readiness_counts = Counter(
        item.readiness_state for item in readiness_results
    )
    verified_claims = sum(
        int(
            claim.reported_outcome is not None
            and claim.reported_outcome.evidence.verified
            and claim.claim_text.evidence.verified
        )
        for claim in best_claims
    )
    reconstructible = sum(
        int(item.accepted_for_reconstruction)
        for item in readiness_results
    )
    decision_ready = sum(
        int(item.accepted_for_decision_stress_test)
        for item in readiness_results
    )
    if not best_claims:
        status = "abstained"
        abstention_reason = "no_quantitative_claims_found"
    elif review_items or verified_claims < len(best_claims):
        status = "needs_review"
        abstention_reason = None
    else:
        status = "completed"
        abstention_reason = None
    audit.append(
        {
            "event": "assign_readiness",
            "readiness_counts": dict(sorted(readiness_counts.items())),
            "accepted_reconstruction_count": reconstructible,
            "decision_stress_test_ready_count": decision_ready,
        }
    )
    result = ClaimAgentRunResult(
        run_id=run_id,
        document_id=document.document_id,
        status=status,
        extracted_claim_count=len(best_claims),
        evidence_verified_claim_count=verified_claims,
        accepted_reconstruction_count=reconstructible,
        decision_stress_test_ready_count=decision_ready,
        readiness_counts=dict(sorted(readiness_counts.items())),
        review_items=review_items,
        abstention_reason=abstention_reason,
        model_mode=model_mode,
        model_id=model_id,
        scientific_question=scientific_question,
        max_claims=max_claims,
        claims_path=str(claims_path),
        readiness_path=str(readiness_path),
        audit_log=audit,
    )
    _write_json(output / "claim_run_result.json", result)
    return result
