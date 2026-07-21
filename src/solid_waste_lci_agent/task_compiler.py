from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TaskStrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaskTarget(TaskStrictModel):
    name: str = Field(min_length=2)
    unit: str = Field(min_length=1)
    output_type: Literal["continuous", "binary", "ranking", "lca_impact"] = (
        "continuous"
    )
    direction: Literal["higher_is_better", "lower_is_better", "target"] = (
        "target"
    )


class TaskSpec(TaskStrictModel):
    task_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_\-]{2,80}$")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    title: str = Field(min_length=3)
    question: str = Field(min_length=10)
    target: TaskTarget
    model_type: Literal[
        "tabular_prediction",
        "process_reconstruction",
        "lca_screening",
        "decision_ranking",
    ]
    functional_unit: str | None = None
    domain_terms: list[str] = Field(default_factory=list)
    constraints: list[str] = Field(default_factory=list)
    source_policy: Literal[
        "paper_pdf",
        "paper_pdf_plus_supplement",
        "paper_plus_author_data",
    ] = "paper_pdf_plus_supplement"

    @field_validator("domain_terms", "constraints")
    @classmethod
    def strip_terms(cls, values: list[str]) -> list[str]:
        return [str(value).strip() for value in values if str(value).strip()]


class TaskField(TaskStrictModel):
    field_id: str = Field(pattern=r"^[a-z][a-z0-9_]{1,100}$")
    label: str
    role: Literal["identity", "material", "process", "target", "evidence"]
    required: bool
    canonical_unit: str | None = None
    aliases: list[str] = Field(default_factory=list)
    evidence_required: bool = True
    source: Literal["core", "target", "corpus_signal"] = "core"


class CorpusFieldEvidence(TaskStrictModel):
    document_index: int = Field(ge=0)
    quote: str = Field(min_length=3)


class CorpusFieldProposal(TaskStrictModel):
    field_id: str = Field(pattern=r"^[a-z][a-z0-9_]{1,100}$")
    label: str = Field(min_length=2)
    role: Literal["material", "process"]
    canonical_unit: str | None = None
    observed_unit_variants: list[str] = Field(default_factory=list)
    aliases: list[str] = Field(default_factory=list)
    evidence: list[CorpusFieldEvidence] = Field(min_length=1)


class CorpusFieldProposalBatch(TaskStrictModel):
    fields: list[CorpusFieldProposal]


class CorpusFieldClaim(TaskStrictModel):
    field_id: str = Field(pattern=r"^[a-z][a-z0-9_]{1,100}$")
    label: str = Field(min_length=2)
    role: Literal["material", "process"]
    canonical_unit: str | None = None
    aliases: str = ""
    quote: str = Field(min_length=3)


class CorpusFieldClaimBatch(TaskStrictModel):
    claims: list[CorpusFieldClaim]


class CompiledTask(TaskStrictModel):
    task_id: str
    task_spec_hash: str
    schema_hash: str
    status: Literal["pilot_ready", "needs_review", "abstained"]
    formal_freeze_status: Literal[
        "blocked_pending_corpus_audit",
        "frozen_for_evaluation",
    ] = "blocked_pending_corpus_audit"
    required_fields: list[TaskField]
    optional_fields: list[TaskField]
    corpus_signal: dict[str, object]
    model_configuration: dict[str, object]
    review_items: list[str] = Field(default_factory=list)


CORE_FIELDS = (
    TaskField(
        field_id="paper_id",
        label="source paper identifier",
        role="identity",
        required=True,
        canonical_unit=None,
        aliases=["paper", "study", "article", "source"],
        source="core",
    ),
    TaskField(
        field_id="material_role",
        label="material and waste role",
        role="material",
        required=True,
        canonical_unit=None,
        aliases=["waste", "residue", "feedstock", "precursor", "raw material"],
        source="core",
    ),
    TaskField(
        field_id="process_route",
        label="process route or unit-operation sequence",
        role="process",
        required=True,
        canonical_unit=None,
        aliases=["process", "route", "treatment", "operation", "conversion"],
        source="core",
    ),
    TaskField(
        field_id="evidence_locator",
        label="page, table, figure and quote evidence",
        role="evidence",
        required=True,
        canonical_unit=None,
        aliases=["page", "table", "figure", "quote", "supplement"],
        source="core",
    ),
)


SIGNAL_FIELDS: tuple[TaskField, ...] = (
    TaskField(
        field_id="temperature_c",
        label="process temperature",
        role="process",
        required=False,
        canonical_unit="degC",
        aliases=["temperature", "°c", "celsius", "heating temperature"],
        source="corpus_signal",
    ),
    TaskField(
        field_id="duration_h",
        label="process duration",
        role="process",
        required=False,
        canonical_unit="h",
        aliases=["duration", "time", "residence time", "curing time"],
        source="corpus_signal",
    ),
    TaskField(
        field_id="moisture_fraction",
        label="moisture or water fraction",
        role="material",
        required=False,
        canonical_unit="fraction",
        aliases=["moisture", "water content", "humidity", "dry basis", "wet basis"],
        source="corpus_signal",
    ),
    TaskField(
        field_id="energy_input_kwh",
        label="electricity or energy input",
        role="process",
        required=False,
        canonical_unit="kWh",
        aliases=["electricity", "energy input", "power consumption", "energy use"],
        source="corpus_signal",
    ),
    TaskField(
        field_id="reagent_consumption",
        label="reagent or additive consumption",
        role="process",
        required=False,
        canonical_unit=None,
        aliases=["reagent", "chemical dosage", "additive", "acid", "alkali", "catalyst"],
        source="corpus_signal",
    ),
    TaskField(
        field_id="liquid_solid_ratio",
        label="liquid-to-solid ratio",
        role="process",
        required=False,
        canonical_unit="L/kg",
        aliases=["liquid solid ratio", "solid liquid ratio", "l/s ratio", "slurry ratio"],
        source="corpus_signal",
    ),
    TaskField(
        field_id="replacement_fraction",
        label="replacement or blending fraction",
        role="material",
        required=False,
        canonical_unit="fraction",
        aliases=["replacement", "substitution", "blend ratio", "incorporation"],
        source="corpus_signal",
    ),
    TaskField(
        field_id="functional_unit_value",
        label="functional-unit amount",
        role="evidence",
        required=False,
        canonical_unit=None,
        aliases=["functional unit", "per kg", "per tonne", "per cubic metre"],
        source="corpus_signal",
    ),
)


TARGET_HINTS: tuple[tuple[tuple[str, ...], TaskField], ...] = (
    (
        ("compressive strength", "compressive_strength", "strength"),
        TaskField(
            field_id="target_compressive_strength",
            label="reported compressive strength",
            role="target",
            required=True,
            canonical_unit="MPa",
            aliases=["compressive strength", "28 d strength", "28-day strength"],
            source="target",
        ),
    ),
    (
        ("recovery yield", "metal recovery", "leaching efficiency", "recovery rate"),
        TaskField(
            field_id="target_recovery_fraction",
            label="recovery or leaching efficiency",
            role="target",
            required=True,
            canonical_unit="fraction",
            aliases=["recovery yield", "recovery rate", "leaching efficiency"],
            source="target",
        ),
    ),
    (
        ("pyrolysis yield", "product yield", "oil yield", "char yield", "gas yield"),
        TaskField(
            field_id="target_product_yield",
            label="thermochemical product yield",
            role="target",
            required=True,
            canonical_unit="fraction",
            aliases=["product yield", "oil yield", "char yield", "gas yield"],
            source="target",
        ),
    ),
    (
        ("gwp", "global warming", "carbon footprint", "climate change"),
        TaskField(
            field_id="target_gwp",
            label="global warming potential or carbon footprint",
            role="target",
            required=True,
            canonical_unit="kg CO2-eq",
            aliases=["GWP", "global warming potential", "carbon footprint"],
            source="target",
        ),
    ),
)


def _canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(value: object) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _norm(value: str) -> str:
    return re.sub(r"\s+", " ", value.casefold().replace("_", " ")).strip()


def _field_present(field: TaskField, corpus_text: str) -> bool:
    normalized = _norm(corpus_text)
    return any(_norm(alias) in normalized for alias in field.aliases)


def _quote_present(quote: str, text: str) -> bool:
    return _norm(quote) in _norm(text)


def validate_corpus_field_proposals(
    proposals: list[CorpusFieldProposal],
    corpus_texts: list[str],
    *,
    existing_field_ids: set[str],
    existing_field_terms: set[str] | None = None,
    minimum_support_documents: int = 2,
) -> tuple[list[TaskField], list[dict[str, Any]]]:
    accepted: list[TaskField] = []
    audit: list[dict[str, Any]] = []
    seen = set(existing_field_ids)
    for proposal in proposals:
        valid_documents: set[int] = set()
        invalid_evidence = 0
        for evidence in proposal.evidence:
            if evidence.document_index >= len(corpus_texts):
                invalid_evidence += 1
                continue
            if _quote_present(
                evidence.quote,
                corpus_texts[evidence.document_index],
            ):
                valid_documents.add(evidence.document_index)
            else:
                invalid_evidence += 1
        reasons: list[str] = []
        if proposal.field_id in seen:
            reasons.append("duplicate_or_reserved_field_id")
        proposal_terms = {
            _norm(proposal.field_id),
            _norm(proposal.label),
            *(_norm(alias) for alias in proposal.aliases),
        }
        if proposal_terms.intersection(existing_field_terms or set()):
            reasons.append("semantic_duplicate_of_existing_field")
        if len(valid_documents) < minimum_support_documents:
            reasons.append("insufficient_verified_document_support")
        if invalid_evidence:
            reasons.append("one_or_more_quotes_not_verified")
        accepted_flag = not reasons
        if accepted_flag:
            accepted.append(
                TaskField(
                    field_id=proposal.field_id,
                    label=proposal.label,
                    role=proposal.role,
                    required=False,
                    canonical_unit=proposal.canonical_unit,
                    aliases=proposal.aliases,
                    evidence_required=True,
                    source="corpus_signal",
                )
            )
            seen.add(proposal.field_id)
        audit.append(
            {
                "field_id": proposal.field_id,
                "label": proposal.label,
                "role": proposal.role,
                "canonical_unit": proposal.canonical_unit,
                "observed_unit_variants": proposal.observed_unit_variants,
                "aliases": proposal.aliases,
                "accepted": accepted_flag,
                "verified_support_documents": sorted(valid_documents),
                "minimum_support_documents": minimum_support_documents,
                "reasons": reasons,
                "evidence": [
                    {
                        "document_index": evidence.document_index,
                        "quote": evidence.quote,
                        "quote_verified": (
                            evidence.document_index < len(corpus_texts)
                            and _quote_present(
                                evidence.quote,
                                corpus_texts[evidence.document_index],
                            )
                        ),
                    }
                    for evidence in proposal.evidence
                ],
            }
        )
    return accepted, audit


def induce_corpus_field_proposals(
    spec: TaskSpec,
    corpus_texts: list[str],
    *,
    client: Any,
    max_chars_per_document: int = 30_000,
    claim_cache_dir: str | Path | None = None,
    max_document_attempts: int = 2,
) -> list[CorpusFieldProposal]:
    high_weight_terms = [
        spec.target.name,
        *spec.domain_terms,
    ]
    supporting_terms = [
        "temperature",
        "time",
        "yield",
        "feedstock",
        "material",
        "method",
        "table",
    ]

    def compact_document(text: str) -> str:
        if len(text) <= max_chars_per_document:
            return text
        page_pattern = re.compile(
            r"(?ms)^\[PAGE\s+(\d+)\]\n(.*?)(?=^\[PAGE\s+\d+\]\n|\Z)"
        )
        pages = page_pattern.findall(text)
        if not pages:
            return text[:max_chars_per_document]
        scored: list[tuple[int, int, str]] = []
        for page_number, page_text in pages:
            normalized = _norm(page_text)
            score = 3 * sum(
                normalized.count(_norm(term))
                for term in high_weight_terms
                if term.strip()
            )
            score += sum(
                normalized.count(_norm(term))
                for term in supporting_terms
            )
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
            reference_markers = page_text.casefold().count("[crossref]")
            numbered_entries = len(
                re.findall(r"(?m)^\s*\d+\.\s*$", page_text)
            )
            if reference_markers >= 3 or numbered_entries >= 4:
                score -= 1_000
            if int(page_number) <= 2:
                score += 1
            scored.append((score, int(page_number), page_text))
        selected: list[tuple[int, str]] = []
        used = 0
        for _, page_number, page_text in sorted(
            scored, key=lambda item: (-item[0], item[1])
        ):
            block = f"[PAGE {page_number}]\n{page_text}\n\n"
            if used + len(block) > max_chars_per_document:
                if selected:
                    continue
                allowance = max(
                    0,
                    max_chars_per_document
                    - len(f"[PAGE {page_number}]\n"),
                )
                selected.append((page_number, page_text[:allowance]))
                used = max_chars_per_document
                break
            selected.append((page_number, page_text))
            used += len(block)
            if used >= max_chars_per_document:
                break
        selected.sort()
        return "\n\n".join(
            f"[PAGE {page_number}]\n{page_text}"
            for page_number, page_text in selected
        )

    system = (
        "You identify candidate predictor fields for one declared scientific "
        "modelling task from one development paper. Do not extract a table of "
        "values and do not infer variables. Return at most 12 material or "
        "process variables explicitly named in this paper that could explain "
        "the declared target. Every claim must contain a short verbatim quote "
        "copied exactly from the supplied text. Do not propose the target, "
        "paper identity, evidence locator, result, experiment, study, generic "
        "material, or generic process as fields. Use stable snake_case field "
        "IDs for variable dimensions, not one field per observed category "
        "(use feedstock_type rather than feedstock_hdpe; reagent_type rather "
        "than sulfuric_acid). Use a canonical unit for numerical variables "
        "and comma-separated aliases. Ignore variables mentioned only inside "
        "cited reference titles. Cross-paper support will be checked "
        "deterministically after all papers are processed."
    )
    # Keep the provider-facing schema deliberately flat. The Codex CLI
    # provider used by the desktop login is substantially more reliable with
    # one array of claim rows than with nested Pydantic $defs and an evidence
    # array inside every proposed field. Claims are grouped deterministically
    # after the model call, and the downstream validator still requires
    # quote-verified support from multiple documents.
    claim_schema = {
        "type": "object",
        "properties": {
            "claims": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "field_id": {"type": "string"},
                        "label": {"type": "string"},
                        "role": {
                            "type": "string",
                            "enum": ["material", "process"],
                        },
                        "canonical_unit": {
                            "type": ["string", "null"],
                        },
                        "aliases": {"type": "string"},
                        "quote": {"type": "string"},
                    },
                    "required": [
                        "field_id",
                        "label",
                        "role",
                        "canonical_unit",
                        "aliases",
                        "quote",
                    ],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["claims"],
        "additionalProperties": False,
    }
    indexed_claims: list[tuple[int, CorpusFieldClaim]] = []
    cache_dir = Path(claim_cache_dir) if claim_cache_dir is not None else None
    if cache_dir is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
    for document_index, text in enumerate(corpus_texts):
        compacted = compact_document(text)
        user = (
            f"TASK_ID: {spec.task_id}\n"
            f"QUESTION: {spec.question}\n"
            f"TARGET: {spec.target.name} [{spec.target.unit}]\n"
            f"DOMAIN TERMS: "
            f"{json.dumps(spec.domain_terms, ensure_ascii=False)}\n"
            f"DEVELOPMENT_DOCUMENT_INDEX: {document_index}\n"
            "DEVELOPMENT DOCUMENT:\n"
            f"{compacted}"
        )
        source_hash = _sha256(text)
        compacted_hash = _sha256(compacted)
        cache_path = (
            cache_dir / f"document_{document_index:03d}.claims.json"
            if cache_dir is not None
            else None
        )
        raw: dict[str, Any] | None = None
        if cache_path is not None and cache_path.exists():
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            client_model = str(
                getattr(client, "model", "custom_model")
            )
            if (
                cached.get("task_id") == spec.task_id
                and cached.get("document_index") == document_index
                and cached.get("source_text_hash") == source_hash
                and cached.get("compacted_text_hash") == compacted_hash
                and cached.get("model") == client_model
            ):
                raw = dict(cached["raw_response"])
        last_error: Exception | None = None
        for _ in range(max(1, max_document_attempts)):
            if raw is not None:
                break
            try:
                raw = client.chat_json_schema(
                    system,
                    user,
                    claim_schema,
                    schema_name="corpus_field_claims",
                )
            except Exception as exc:
                last_error = exc
        if raw is None:
            if last_error is not None:
                raise last_error
            raise RuntimeError(
                f"no schema-induction response for document {document_index}"
            )
        if cache_path is not None:
            cache_path.write_text(
                json.dumps(
                    {
                        "task_id": spec.task_id,
                        "document_index": document_index,
                        "source_text_hash": source_hash,
                        "compacted_text_hash": compacted_hash,
                        "model": str(
                            getattr(client, "model", "custom_model")
                        ),
                        "raw_response": raw,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        claims = CorpusFieldClaimBatch.model_validate(raw).claims
        indexed_claims.extend(
            (document_index, claim) for claim in claims
        )

    grouped: dict[str, list[tuple[int, CorpusFieldClaim]]] = {}
    for document_index, claim in indexed_claims:
        grouped.setdefault(claim.field_id, []).append(
            (document_index, claim)
        )

    proposals: list[CorpusFieldProposal] = []
    for field_id, field_claims in grouped.items():
        roles = {claim.role for _, claim in field_claims}
        unit_variants = {
            claim.canonical_unit
            for _, claim in field_claims
            if claim.canonical_unit
        }
        # Conflicting claim rows are not repaired by guessing. They are
        # omitted before quote validation and therefore cannot enter a schema.
        if len(roles) != 1:
            continue
        alias_values: list[str] = []
        for _, claim in field_claims:
            for alias in re.split(r"[,;|]", claim.aliases):
                cleaned = alias.strip()
                if cleaned and cleaned not in alias_values:
                    alias_values.append(cleaned)
        proposals.append(
            CorpusFieldProposal(
                field_id=field_id,
                label=field_claims[0][1].label,
                role=field_claims[0][1].role,
                canonical_unit=next(
                    (
                        claim.canonical_unit
                        for _, claim in field_claims
                        if claim.canonical_unit
                    ),
                    None,
                ),
                observed_unit_variants=sorted(unit_variants),
                aliases=alias_values,
                evidence=[
                    CorpusFieldEvidence(
                        document_index=document_index,
                        quote=claim.quote,
                    )
                    for document_index, claim in field_claims
                ],
            )
        )
    return proposals


def _copy_field(field: TaskField, *, required: bool | None = None) -> TaskField:
    payload = field.model_dump()
    if required is not None:
        payload["required"] = required
    payload["aliases"] = list(field.aliases)
    return TaskField.model_validate(payload)


def compile_task_spec(
    spec: TaskSpec,
    *,
    corpus_texts: list[str] | None = None,
    corpus_field_proposals: list[CorpusFieldProposal] | None = None,
    minimum_proposal_support_documents: int = 2,
) -> CompiledTask:
    texts = [str(text) for text in (corpus_texts or []) if str(text).strip()]
    corpus_text = "\n".join(texts)
    target_text = _norm(
        " ".join(
            [
                spec.target.name,
                spec.target.unit,
                spec.question,
                *spec.domain_terms,
            ]
        )
    )
    required = [_copy_field(field) for field in CORE_FIELDS]
    optional: list[TaskField] = []
    target_field: TaskField | None = None
    for aliases, field in TARGET_HINTS:
        if any(_norm(alias) in target_text for alias in aliases):
            payload = field.model_dump()
            payload["canonical_unit"] = spec.target.unit
            target_field = TaskField.model_validate(payload)
            break
    if target_field is None:
        safe_name = re.sub(r"[^a-z0-9]+", "_", _norm(spec.target.name))
        safe_name = safe_name.strip("_") or "target_value"
        target_field = TaskField(
            field_id=f"target_{safe_name[:80]}",
            label=spec.target.name,
            role="target",
            required=True,
            canonical_unit=spec.target.unit,
            aliases=[spec.target.name],
            source="target",
        )
    required.append(target_field)

    signals_found: list[str] = []
    for field in SIGNAL_FIELDS:
        if _field_present(field, corpus_text) or _field_present(field, target_text):
            optional.append(_copy_field(field))
            signals_found.append(field.field_id)

    proposal_audit: list[dict[str, Any]] = []
    if corpus_field_proposals:
        existing_fields = [*required, *optional]
        accepted, proposal_audit = validate_corpus_field_proposals(
            corpus_field_proposals,
            texts,
            existing_field_ids={
                field.field_id for field in existing_fields
            },
            existing_field_terms={
                _norm(term)
                for field in existing_fields
                for term in [field.field_id, field.label, *field.aliases]
                if term.strip()
            },
            minimum_support_documents=minimum_proposal_support_documents,
        )
        optional.extend(accepted)
        signals_found.extend(field.field_id for field in accepted)

    if not texts:
        status = "needs_review"
        review_items = [
            "no development corpus supplied; optional fields are not evidence-based",
            "run corpus audit before freezing the task schema",
        ]
    elif len(texts) < 3:
        status = "needs_review"
        review_items = [
            "fewer than three development documents supplied",
            "corpus signal is provisional and must not be used as formal evaluation",
        ]
    else:
        status = "pilot_ready"
        review_items = []

    task_hash = _sha256(spec.model_dump(mode="json"))
    schema_payload = {
        "required_fields": [field.model_dump(mode="json") for field in required],
        "optional_fields": [field.model_dump(mode="json") for field in optional],
    }
    schema_hash = _sha256(schema_payload)
    model_configuration = {
        "model_type": spec.model_type,
        "target": spec.target.model_dump(mode="json"),
        "split_unit": "paper",
        "author_group_leakage_forbidden": True,
        "random_row_split_forbidden": True,
        "evidence_required_for_accepted_values": True,
        "abstain_on_missing_required_target": True,
    }
    return CompiledTask(
        task_id=spec.task_id,
        task_spec_hash=task_hash,
        schema_hash=schema_hash,
        status=status,
        formal_freeze_status="blocked_pending_corpus_audit",
        required_fields=required,
        optional_fields=optional,
        corpus_signal={
            "development_document_count": len(texts),
            "signal_fields_detected": signals_found,
            "target_field_id": target_field.field_id,
            "model_proposal_audit": proposal_audit,
            "model_proposed_fields_accepted": sum(
                bool(item["accepted"]) for item in proposal_audit
            ),
            "model_proposed_fields_rejected": sum(
                not bool(item["accepted"]) for item in proposal_audit
            ),
        },
        model_configuration=model_configuration,
        review_items=review_items,
    )


def load_task_spec(path: str | Path) -> TaskSpec:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    return TaskSpec.model_validate(payload)


def compile_task_from_file(
    task_path: str | Path,
    *,
    corpus_texts: list[str] | None = None,
) -> CompiledTask:
    return compile_task_spec(load_task_spec(task_path), corpus_texts=corpus_texts)
