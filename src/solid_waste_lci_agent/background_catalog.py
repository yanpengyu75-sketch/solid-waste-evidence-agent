from __future__ import annotations

import csv
import hashlib
import io
import json
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable


@dataclass(frozen=True)
class ProcessRecord:
    database_name: str
    archive_path: str
    process_id: str
    process_name: str
    category: str
    location: str
    process_type: str
    version: str
    valid_from: str
    valid_until: str
    copyright_protected: str


def sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _location_name(value: object) -> str:
    if isinstance(value, dict):
        return str(value.get("name") or value.get("@id") or "")
    return str(value or "")


def iter_jsonld_processes(
    archive_path: str | Path, database_name: str
) -> Iterable[ProcessRecord]:
    archive_path = Path(archive_path)
    with zipfile.ZipFile(archive_path) as archive:
        process_payloads = [
            archive.read(member)
            for member in archive.namelist()
            if member.startswith("processes/") and member.endswith(".json")
        ]
        for member in archive.namelist():
            if member == "meta.zip" or member.endswith("/meta.zip"):
                with zipfile.ZipFile(io.BytesIO(archive.read(member))) as metadata:
                    process_payloads.extend(
                        metadata.read(nested_member)
                        for nested_member in metadata.namelist()
                        if nested_member.startswith("processes/")
                        and nested_member.endswith(".json")
                    )
        for payload in process_payloads:
            data = json.loads(payload)
            documentation = data.get("processDocumentation") or {}
            yield ProcessRecord(
                database_name=database_name,
                archive_path=str(archive_path),
                process_id=str(data.get("@id") or data.get("id") or ""),
                process_name=str(data.get("name") or ""),
                category=str(data.get("category") or ""),
                location=_location_name(data.get("location")),
                process_type=str(data.get("processType") or ""),
                version=str(data.get("version") or ""),
                valid_from=str(documentation.get("validFrom") or ""),
                valid_until=str(documentation.get("validUntil") or ""),
                copyright_protected=str(
                    documentation.get("isCopyrightProtected")
                    if "isCopyrightProtected" in documentation
                    else ""
                ),
            )


def write_process_index(records: Iterable[ProcessRecord], output_path: str | Path) -> int:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows = list(records)
    with output_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=list(asdict(rows[0]).keys()),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)
    return len(rows)


def search_processes(
    records: Iterable[ProcessRecord], terms: Iterable[str]
) -> list[ProcessRecord]:
    normalized_terms = [term.casefold() for term in terms]
    return [
        record
        for record in records
        if any(term in record.process_name.casefold() for term in normalized_terms)
    ]
