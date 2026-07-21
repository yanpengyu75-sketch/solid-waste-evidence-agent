from __future__ import annotations

import argparse
import csv
import json
import os
from collections import Counter, defaultdict, deque
from pathlib import Path
import re
import time
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = (
    ROOT / "configs/evidence_readiness_cross_process_discovery_v1.json"
)
DEFAULT_OUTPUT = (
    ROOT
    / "data/corpus/discovery/evidence_readiness_v3"
    / "candidate_manifest.csv"
)
DEFAULT_AUDIT = (
    ROOT
    / "results/evidence_readiness_v3"
    / "discovery_audit.json"
)


FIELDS = [
    "candidate_id",
    "process_family",
    "query",
    "openalex_id",
    "doi",
    "title",
    "publication_year",
    "journal",
    "first_author",
    "cited_by_count",
    "oa_status",
    "oa_url",
    "publisher_pdf_url",
    "machine_triage_status",
    "machine_triage_reason",
    "repository_history_status",
    "formal_inclusion_status",
    "fulltext_status",
]


DOI_PATTERN = re.compile(r"10\.\d{4,9}/[^\s\"'<>]+", re.IGNORECASE)


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _repository_dois() -> set[str]:
    dois: set[str] = set()
    excluded_roots = {
        (
            ROOT
            / "data/corpus/discovery/evidence_readiness_v3"
        ).resolve(),
    }
    for base in [ROOT / "configs", ROOT / "data/corpus", ROOT / "results"]:
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix.casefold() not in {
                ".json",
                ".csv",
                ".md",
                ".yaml",
                ".yml",
            }:
                continue
            resolved = path.resolve()
            if any(
                excluded == resolved or excluded in resolved.parents
                for excluded in excluded_roots
            ):
                continue
            if resolved == DEFAULT_AUDIT.resolve():
                continue
            try:
                text = path.read_text(
                    encoding="utf-8-sig",
                    errors="ignore",
                )
            except OSError:
                continue
            for match in DOI_PATTERN.findall(text):
                doi = match.rstrip(".,;:)]}").casefold()
                dois.add(doi)
    return dois


def _fetch_works(
    *,
    query: str,
    start: str,
    end: str,
    per_page: int,
) -> list[dict[str, Any]]:
    works: list[dict[str, Any]] = []
    page_size = min(per_page, 100)
    page = 1
    while len(works) < per_page:
        params = {
            "search": query,
            "filter": (
                f"from_publication_date:{start},"
                f"to_publication_date:{end},type:article"
            ),
            "per-page": min(page_size, per_page - len(works)),
            "page": page,
            "select": (
                "id,doi,title,publication_year,primary_location,"
                "open_access,cited_by_count,type,is_retracted,authorships"
            ),
        }
        api_key = os.environ.get("OPENALEX_API_KEY", "").strip()
        if api_key:
            params["api_key"] = api_key
        url = "https://api.openalex.org/works?" + urlencode(params)
        request = Request(
            url,
            headers={"User-Agent": "solid-waste-evidence-readiness/1.0"},
        )
        with urlopen(request, timeout=60) as response:
            payload = json.load(response)
        batch = list(payload.get("results", []))
        works.extend(batch)
        if len(batch) < params["per-page"]:
            break
        page += 1
    return works


def _source(work: dict[str, Any]) -> dict[str, Any]:
    return (work.get("primary_location") or {}).get("source") or {}


def _doi(work: dict[str, Any]) -> str:
    return str(work.get("doi") or "").removeprefix(
        "https://doi.org/"
    ).strip().casefold()


def _first_author(work: dict[str, Any]) -> str:
    authorships = work.get("authorships") or []
    if not authorships:
        return ""
    return str((authorships[0].get("author") or {}).get(
        "display_name", ""
    ))


def _triage(
    title: str,
    *,
    exclude_terms: list[str],
    review_terms: list[str],
    journal: str = "",
) -> tuple[str, str]:
    normalized = " ".join(
        title.casefold().replace("‐", "-").replace("‑", "-").split()
    )
    normalized_journal = " ".join(journal.casefold().split())
    if normalized_journal.startswith("nature reviews"):
        return "exclude_candidate", "review_journal:nature reviews"
    matched_exclude = [
        term for term in exclude_terms if term in normalized
    ]
    if matched_exclude:
        return "exclude_candidate", (
            "title_exclusion_term:" + "|".join(matched_exclude)
        )
    matched_review = [
        term for term in review_terms if term in normalized
    ]
    if matched_review:
        return "needs_review", (
            "title_secondary_analysis_term:" + "|".join(matched_review)
        )
    return "include_candidate", "metadata_title_triage_pass"


def _year_round_robin(
    rows: list[dict[str, Any]],
    *,
    target: int,
) -> list[dict[str, Any]]:
    by_year: dict[int, deque[dict[str, Any]]] = defaultdict(deque)
    for row in rows:
        by_year[int(row["publication_year"])].append(row)
    selected: list[dict[str, Any]] = []
    years = sorted(by_year, reverse=True)
    while years and len(selected) < target:
        remaining: list[int] = []
        for year in years:
            if by_year[year] and len(selected) < target:
                selected.append(by_year[year].popleft())
            if by_year[year]:
                remaining.append(year)
        years = remaining
    return selected


def discover(
    config: dict[str, Any],
    *,
    repository_dois: set[str] | None = None,
) -> tuple[list[dict[str, Any]], dict]:
    repository_dois = repository_dois or set()
    target = int(config["target_per_process_family"])
    request_count = int(config["request_per_process_family"])
    window = config["publication_window"]
    triage = config["machine_triage_rules"]
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    family_audit: list[dict[str, Any]] = []

    for family in config["process_families"]:
        works = _fetch_works(
            query=family["query"],
            start=window["start"],
            end=window["end"],
            per_page=request_count,
        )
        candidates: list[dict[str, Any]] = []
        raw_statuses: Counter[str] = Counter()
        excluded_missing_metadata = 0
        duplicates = 0
        for work in works:
            if work.get("is_retracted"):
                raw_statuses["exclude_candidate"] += 1
                continue
            doi = _doi(work)
            source = _source(work)
            title = str(work.get("title") or "").strip()
            year = work.get("publication_year")
            if (
                not doi
                or not title
                or not year
                or source.get("type") != "journal"
            ):
                excluded_missing_metadata += 1
                continue
            dedup_key = "doi:" + doi
            if dedup_key in seen:
                duplicates += 1
                continue
            status, reason = _triage(
                title,
                exclude_terms=triage["exclude_title_terms"],
                review_terms=triage["needs_review_title_terms"],
                journal=str(source.get("display_name") or ""),
            )
            raw_statuses[status] += 1
            if status == "exclude_candidate":
                continue
            location = work.get("primary_location") or {}
            oa = work.get("open_access") or {}
            candidates.append(
                {
                    "candidate_id": "",
                    "process_family": family["process_family"],
                    "query": family["query"],
                    "openalex_id": work.get("id") or "",
                    "doi": doi,
                    "title": title,
                    "publication_year": int(year),
                    "journal": source.get("display_name") or "",
                    "first_author": _first_author(work),
                    "cited_by_count": int(
                        work.get("cited_by_count") or 0
                    ),
                    "oa_status": oa.get("oa_status") or "",
                    "oa_url": oa.get("oa_url") or "",
                    "publisher_pdf_url": location.get("pdf_url") or "",
                    "machine_triage_status": status,
                    "machine_triage_reason": reason,
                    "repository_history_status": (
                        "known_in_repository_history"
                        if doi in repository_dois
                        else "not_found_in_repository_history"
                    ),
                    "formal_inclusion_status": "not_assessed",
                    "fulltext_status": "not_retrieved",
                }
            )
        family_selected = _year_round_robin(
            candidates,
            target=target,
        )
        for row in family_selected:
            seen.add("doi:" + row["doi"])
            row["candidate_id"] = (
                f"{family['process_family']}__"
                f"{len(selected) + 1:04d}"
            )
            selected.append(row)
        family_audit.append(
            {
                "process_family": family["process_family"],
                "query": family["query"],
                "api_results": len(works),
                "eligible_after_metadata_and_title_triage": len(
                    candidates
                ),
                "selected": len(family_selected),
                "target": target,
                "title_triage_counts": dict(raw_statuses),
                "excluded_missing_required_metadata": (
                    excluded_missing_metadata
                ),
                "duplicates_against_earlier_families": duplicates,
            }
        )
        time.sleep(0.1)

    expected = target * len(config["process_families"])
    audit = {
        "discovery_id": config["discovery_id"],
        "role": config["role"],
        "generated_at": "2026-07-16",
        "candidate_count": len(selected),
        "expected_candidate_count": expected,
        "target_reached": len(selected) == expected,
        "process_family_counts": dict(
            Counter(row["process_family"] for row in selected)
        ),
        "publication_year_counts": dict(
            sorted(
                Counter(
                    str(row["publication_year"]) for row in selected
                ).items()
            )
        ),
        "oa_status_counts": dict(
            Counter(row["oa_status"] for row in selected)
        ),
        "machine_triage_counts": dict(
            Counter(row["machine_triage_status"] for row in selected)
        ),
        "repository_history_counts": dict(
            Counter(
                row["repository_history_status"] for row in selected
            )
        ),
        "duplicate_doi_count": len(selected)
        - len({row["doi"] for row in selected}),
        "formal_inclusion_completed": False,
        "formal_use_allowed": False,
        "family_audit": family_audit,
        "claim_boundary": config["claim_boundary"],
    }
    return selected, audit


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Build a balanced cross-process metadata candidate pool from "
            "OpenAlex without making full-text inclusion decisions."
        )
    )
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--audit", default=str(DEFAULT_AUDIT))
    args = parser.parse_args()
    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    audit_path = Path(args.audit)
    if not audit_path.is_absolute():
        audit_path = ROOT / audit_path
    rows, audit = discover(
        _read_json(config_path),
        repository_dois=_repository_dois(),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    audit_path.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if audit["target_reached"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
