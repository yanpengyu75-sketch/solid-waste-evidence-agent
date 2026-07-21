from __future__ import annotations

import csv
import hashlib
import json
import math
from pathlib import Path
from typing import Any, Literal

from openpyxl import load_workbook
from pydantic import BaseModel, ConfigDict, Field

from .evidence_readiness import EvidenceAnchor, ReportedOutcome


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReconstructionSpec(StrictModel):
    reconstruction_id: str
    claim_id: str
    operation: Literal[
        "scalar_from_single_row",
        "range_from_values",
        "replicates_from_values",
        "curve_from_xy",
        "ranking_from_scores",
        "optimum_from_xy",
    ]
    source_path: str
    source_sha256: str
    source_type: Literal[
        "publisher_dataset",
        "author_dataset",
        "author_code_output",
        "machine_readable_table_verified_against_pdf",
    ]
    sheet_name: str | None = None
    value_column: str | None = None
    x_column: str | None = None
    y_column: str | None = None
    item_column: str | None = None
    score_column: str | None = None
    direction: Literal["maximize", "minimize"] | None = None
    parameter_name: str | None = None
    parameter_unit: str | None = None
    unit_or_type: str
    basis: str
    source_locator: str


class ReconstructionRunResult(StrictModel):
    reconstruction_id: str
    claim_id: str
    status: Literal["completed", "needs_review", "failed"]
    reconstructed_outcome: ReportedOutcome | None
    source_hash_verified: bool
    source_row_count: int
    review_items: list[str] = Field(default_factory=list)
    audit_log: list[dict[str, Any]] = Field(default_factory=list)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_rows(
    path: Path,
    *,
    sheet_name: str | None = None,
) -> list[dict[str, Any]]:
    if path.suffix.casefold() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))
    if path.suffix.casefold() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            payload = payload.get("rows")
        if not isinstance(payload, list) or not all(
            isinstance(row, dict) for row in payload
        ):
            raise ValueError("JSON source must contain a list of row objects")
        return payload
    if path.suffix.casefold() == ".xlsx":
        if not sheet_name:
            raise ValueError("sheet_name is required for XLSX source")
        workbook = load_workbook(
            path,
            read_only=True,
            data_only=True,
        )
        if sheet_name not in workbook.sheetnames:
            raise ValueError(f"XLSX sheet not found: {sheet_name}")
        sheet = workbook[sheet_name]
        raw_rows = [
            list(row)
            for row in sheet.iter_rows(values_only=True)
            if any(value is not None for value in row)
        ]
        if len(raw_rows) < 2:
            raise ValueError("XLSX sheet has no data rows")
        headers = [
            str(value).strip() if value is not None else ""
            for value in raw_rows[0]
        ]
        if any(not header for header in headers):
            raise ValueError("XLSX header row contains empty columns")
        if len(headers) != len(set(headers)):
            raise ValueError("XLSX header row contains duplicate columns")
        return [
            {
                header: value
                for header, value in zip(
                    headers,
                    raw,
                    strict=True,
                )
            }
            for raw in raw_rows[1:]
        ]
    raise ValueError("reconstruction source must be CSV, JSON or XLSX")


def _number(value: Any, *, field: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field} is boolean, not numeric")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field} is not numeric: {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field} is not finite")
    return number


def _required(spec: ReconstructionSpec, name: str) -> str:
    value = getattr(spec, name)
    if not value:
        raise ValueError(
            f"{name} is required for operation {spec.operation}"
        )
    return str(value)


def _source_evidence(
    spec: ReconstructionSpec,
    *,
    row_count: int,
) -> EvidenceAnchor:
    return EvidenceAnchor(
        page=None,
        locator=spec.source_locator,
        table_or_figure=spec.source_type,
        quote=(
            f"machine-readable source rows={row_count}; "
            f"sha256={spec.source_sha256}"
        ),
        verified=True,
        verification_note=(
            "reconstructed directly from the hash-verified source file"
        ),
    )


def reconstruct_reported_outcome(
    spec: ReconstructionSpec,
    *,
    root: str | Path,
) -> ReconstructionRunResult:
    root = Path(root).resolve()
    source = (root / spec.source_path).resolve()
    audit_log: list[dict[str, Any]] = []
    review_items: list[str] = []
    if root not in source.parents:
        return ReconstructionRunResult(
            reconstruction_id=spec.reconstruction_id,
            claim_id=spec.claim_id,
            status="failed",
            reconstructed_outcome=None,
            source_hash_verified=False,
            source_row_count=0,
            review_items=["source_path_outside_root"],
            audit_log=[],
        )
    if not source.exists():
        return ReconstructionRunResult(
            reconstruction_id=spec.reconstruction_id,
            claim_id=spec.claim_id,
            status="failed",
            reconstructed_outcome=None,
            source_hash_verified=False,
            source_row_count=0,
            review_items=["source_file_missing"],
            audit_log=[],
        )
    observed_hash = _sha256(source)
    hash_verified = observed_hash == spec.source_sha256
    audit_log.append(
        {
            "event": "verify_source",
            "path": spec.source_path,
            "expected_sha256": spec.source_sha256,
            "observed_sha256": observed_hash,
            "verified": hash_verified,
        }
    )
    if not hash_verified:
        return ReconstructionRunResult(
            reconstruction_id=spec.reconstruction_id,
            claim_id=spec.claim_id,
            status="failed",
            reconstructed_outcome=None,
            source_hash_verified=False,
            source_row_count=0,
            review_items=["source_hash_mismatch"],
            audit_log=audit_log,
        )
    try:
        rows = _read_rows(source, sheet_name=spec.sheet_name)
    except ValueError as exc:
        return ReconstructionRunResult(
            reconstruction_id=spec.reconstruction_id,
            claim_id=spec.claim_id,
            status="failed",
            reconstructed_outcome=None,
            source_hash_verified=True,
            source_row_count=0,
            review_items=[str(exc)],
            audit_log=audit_log,
        )
    if not rows:
        return ReconstructionRunResult(
            reconstruction_id=spec.reconstruction_id,
            claim_id=spec.claim_id,
            status="failed",
            reconstructed_outcome=None,
            source_hash_verified=True,
            source_row_count=0,
            review_items=["source_contains_no_rows"],
            audit_log=audit_log,
        )

    try:
        if spec.operation == "scalar_from_single_row":
            column = _required(spec, "value_column")
            if len(rows) != 1:
                review_items.append(
                    "scalar_source_requires_exactly_one_row"
                )
                values: list[Any] = []
            else:
                values = [_number(rows[0].get(column), field=column)]
            kind = "scalar"
        elif spec.operation in {
            "range_from_values",
            "replicates_from_values",
        }:
            column = _required(spec, "value_column")
            numeric = [
                _number(row.get(column), field=column) for row in rows
            ]
            if spec.operation == "range_from_values":
                values = [min(numeric), max(numeric)]
                kind = "range"
            else:
                values = numeric
                kind = "replicates"
        elif spec.operation == "curve_from_xy":
            x_column = _required(spec, "x_column")
            y_column = _required(spec, "y_column")
            points = sorted(
                (
                    _number(row.get(x_column), field=x_column),
                    _number(row.get(y_column), field=y_column),
                )
                for row in rows
            )
            if len({x for x, _ in points}) != len(points):
                review_items.append("duplicate_curve_x_values")
            values = [{"x": x, "y": y} for x, y in points]
            kind = "curve"
        elif spec.operation == "ranking_from_scores":
            item_column = _required(spec, "item_column")
            score_column = _required(spec, "score_column")
            direction = _required(spec, "direction")
            scored = [
                (
                    str(row.get(item_column, "")).strip(),
                    _number(row.get(score_column), field=score_column),
                )
                for row in rows
            ]
            if any(not item for item, _ in scored):
                review_items.append("ranking_item_missing")
            if len({item for item, _ in scored}) != len(scored):
                review_items.append("ranking_item_duplicate")
            scored.sort(
                key=lambda item: item[1],
                reverse=direction == "maximize",
            )
            values = [item for item, _ in scored]
            kind = "ranking"
        else:
            x_column = _required(spec, "x_column")
            y_column = _required(spec, "y_column")
            direction = _required(spec, "direction")
            parameter_name = _required(spec, "parameter_name")
            points = [
                (
                    _number(row.get(x_column), field=x_column),
                    _number(row.get(y_column), field=y_column),
                )
                for row in rows
            ]
            target = (
                max(y for _, y in points)
                if direction == "maximize"
                else min(y for _, y in points)
            )
            winners = [x for x, y in points if y == target]
            if len(winners) != 1:
                review_items.append("optimum_is_tied")
            values = [
                {
                    "name": parameter_name,
                    "value": winners[0],
                    "unit": spec.parameter_unit,
                }
            ]
            kind = "optimum"
    except ValueError as exc:
        return ReconstructionRunResult(
            reconstruction_id=spec.reconstruction_id,
            claim_id=spec.claim_id,
            status="failed",
            reconstructed_outcome=None,
            source_hash_verified=True,
            source_row_count=len(rows),
            review_items=[str(exc)],
            audit_log=audit_log,
        )

    if review_items:
        return ReconstructionRunResult(
            reconstruction_id=spec.reconstruction_id,
            claim_id=spec.claim_id,
            status="needs_review",
            reconstructed_outcome=None,
            source_hash_verified=True,
            source_row_count=len(rows),
            review_items=review_items,
            audit_log=audit_log,
        )
    outcome = ReportedOutcome(
        kind=kind,
        values=values,
        unit_or_type=spec.unit_or_type,
        basis=spec.basis,
        evidence=_source_evidence(spec, row_count=len(rows)),
    )
    audit_log.append(
        {
            "event": "reconstruct_outcome",
            "operation": spec.operation,
            "kind": kind,
            "value_count": len(values),
        }
    )
    return ReconstructionRunResult(
        reconstruction_id=spec.reconstruction_id,
        claim_id=spec.claim_id,
        status="completed",
        reconstructed_outcome=outcome,
        source_hash_verified=True,
        source_row_count=len(rows),
        review_items=[],
        audit_log=audit_log,
    )
