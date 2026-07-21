from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FactorRecord:
    factor_key: str
    value: float
    unit: str
    geography: str
    source_type: str
    source_id: str
    status: str
    notes: str


def load_factor_records(path: str | Path) -> list[FactorRecord]:
    with Path(path).open(newline="", encoding="utf-8") as stream:
        return [
            FactorRecord(
                factor_key=row["factor_key"],
                value=float(row["value"]),
                unit=row["unit"],
                geography=row["geography"],
                source_type=row["source_type"],
                source_id=row["source_id"],
                status=row["status"],
                notes=row.get("notes", ""),
            )
            for row in csv.DictReader(stream)
        ]


def load_factor_dict(
    path: str | Path, *, allowed_statuses: tuple[str, ...] = ("published", "fixture")
) -> dict[str, float]:
    records = load_factor_records(path)
    selected = {
        record.factor_key: record.value
        for record in records
        if record.status in allowed_statuses
    }
    if not selected:
        raise ValueError(f"No usable factors found in {path}")
    return selected


def load_multi_impact_factor_dict(
    path: str | Path,
    *,
    allowed_statuses: tuple[str, ...] = ("published", "fixture"),
) -> dict[str, dict[str, float]]:
    """Load a long-format factor registry keyed by impact then factor."""
    selected: dict[str, dict[str, float]] = {}
    with Path(path).open(newline="", encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if row["status"] not in allowed_statuses:
                continue
            selected.setdefault(row["impact_key"], {})[
                row["factor_key"]
            ] = float(row["value"])
    if not selected:
        raise ValueError(f"No usable multi-impact factors found in {path}")
    return selected
