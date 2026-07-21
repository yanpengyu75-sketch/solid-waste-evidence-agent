from __future__ import annotations

import csv
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .corpus_discovery import (
    fetch_openalex_query,
    normalise_doi,
    reconstruct_abstract,
)
from .task_compiler import TaskSpec, compile_task_spec


SOLID_WASTE_TERMS = {
    "waste",
    "residue",
    "slag",
    "ash",
    "tailings",
    "sludge",
    "gangue",
    "spent",
    "discarded",
    "recycled",
    "e-waste",
    "electronic waste",
    "battery",
    "plastic",
    "mine waste",
    "industrial by-product",
    "industrial byproduct",
}
EXPERIMENT_TERMS = {
    "experimental",
    "experiment",
    "batch",
    "temperature",
    "duration",
    "time",
    "concentration",
    "dosage",
    "yield",
    "recovery",
    "reactor",
    "kinetics",
    "optimization",
    "optimisation",
}
REVIEW_TERMS = {
    "review",
    "bibliometric",
    "scientometric",
    "meta-analysis",
    "perspective",
    "state of the art",
}
SECONDARY_MODEL_TERMS = {
    "machine learning",
    "deep learning",
    "prediction model",
    "artificial neural network",
    "data-driven",
}


def build_task_queries(spec: TaskSpec) -> list[str]:
    base = [
        f"industrial solid waste {spec.target.name} experimental",
        f"waste valorization {spec.target.name} process",
    ]
    for term in spec.domain_terms[:4]:
        base.append(f"{term} solid waste {spec.target.name}")
    seen: set[str] = set()
    queries: list[str] = []
    for query in base:
        normalized = re.sub(r"\s+", " ", query.casefold()).strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            queries.append(query)
    return queries


def _contains_any(text: str, terms: Iterable[str]) -> bool:
    return any(term.casefold() in text for term in terms)


def _target_aliases(spec: TaskSpec) -> list[str]:
    compiled = compile_task_spec(spec)
    return [
        alias.casefold()
        for field in compiled.required_fields
        if field.role == "target"
        for alias in [field.label, *field.aliases, spec.target.name]
    ]


def score_task_record(
    spec: TaskSpec,
    *,
    title: str,
    abstract: str,
) -> tuple[int, str, list[str]]:
    title_lower = title.casefold()
    text = f"{title} {abstract}".casefold()
    reasons: list[str] = []
    score = 0
    target_hit = _contains_any(text, _target_aliases(spec))
    domain_hit = _contains_any(text, spec.domain_terms)
    waste_hit = _contains_any(text, SOLID_WASTE_TERMS)
    if target_hit:
        score += 4
        reasons.append("target_signal")
    if domain_hit:
        score += 3
        reasons.append("domain_term")
    if waste_hit:
        score += 3
        reasons.append("solid_waste_signal")
    if _contains_any(text, EXPERIMENT_TERMS):
        score += 2
        reasons.append("experimental_signal")
    if abstract:
        score += 1
        reasons.append("abstract_available")
    if _contains_any(title_lower, REVIEW_TERMS):
        score -= 10
        reasons.append("review_risk")
    if _contains_any(title_lower, SECONDARY_MODEL_TERMS):
        score -= 3
        reasons.append("secondary_model_risk")
    secondary_model_risk = _contains_any(
        title_lower, SECONDARY_MODEL_TERMS
    )
    if (
        score >= 10
        and target_hit
        and domain_hit
        and waste_hit
        and not secondary_model_risk
    ):
        status = "high_priority_candidate"
    elif score >= 7 and target_hit and (domain_hit or waste_hit):
        status = "needs_fulltext_review"
    else:
        status = "low_priority_metadata_hit"
    return score, status, reasons


def canonical_task_record(
    spec: TaskSpec,
    work: dict[str, Any],
    query: str,
) -> dict[str, Any]:
    title = str(work.get("display_name") or "").strip()
    abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
    score, status, reasons = score_task_record(
        spec,
        title=title,
        abstract=abstract,
    )
    primary = work.get("primary_location") or {}
    best_oa = work.get("best_oa_location") or {}
    source = primary.get("source") or {}
    open_access = work.get("open_access") or {}
    doi = normalise_doi(work.get("doi"))
    pdf_url = best_oa.get("pdf_url") or primary.get("pdf_url") or ""
    landing_url = (
        best_oa.get("landing_page_url")
        or primary.get("landing_page_url")
        or work.get("doi")
        or work.get("id")
        or ""
    )
    author_names = [
        str((item.get("author") or {}).get("display_name") or "")
        for item in (work.get("authorships") or [])
    ]
    return {
        "task_id": spec.task_id,
        "openalex_id": work.get("id") or "",
        "paper_id": doi or str(work.get("id") or "").rsplit("/", 1)[-1],
        "doi": doi,
        "title": title,
        "journal": source.get("display_name") or "",
        "publication_date": work.get("publication_date") or "",
        "year": work.get("publication_year") or "",
        "cited_by_count": work.get("cited_by_count") or 0,
        "is_oa": bool(open_access.get("is_oa")),
        "oa_status": open_access.get("oa_status") or "",
        "pdf_url": pdf_url,
        "landing_url": landing_url,
        "has_abstract": bool(abstract),
        "abstract": abstract,
        "author_group_seed": "|".join(author_names[:3]),
        "task_relevance_score": score,
        "candidate_status": status,
        "candidate_reasons": "|".join(reasons),
        "matched_queries": query,
        "formal_inclusion_status": "not_assessed",
        "read_status": "not_read",
    }


def _crossref_date(item: dict[str, Any]) -> str:
    for key in ("published-online", "published-print", "issued", "created"):
        date_parts = (item.get(key) or {}).get("date-parts") or []
        if not date_parts or not date_parts[0]:
            continue
        values = [int(value) for value in date_parts[0][:3]]
        while len(values) < 3:
            values.append(1)
        return f"{values[0]:04d}-{values[1]:02d}-{values[2]:02d}"
    return ""


def fetch_crossref_query(
    query: str,
    *,
    rows: int = 100,
) -> list[dict[str, Any]]:
    params = {
        "query.bibliographic": query,
        "filter": (
            "type:journal-article,from-pub-date:2015-01-01,"
            "until-pub-date:2026-07-15"
        ),
        "rows": str(rows),
        "select": (
            "DOI,title,abstract,container-title,published-online,"
            "published-print,issued,created,is-referenced-by-count,"
            "URL,link,author"
        ),
    }
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "solid-waste-literature-to-model-agent/2.0"
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        payload = json.load(response)
    return list((payload.get("message") or {}).get("items") or [])


def canonical_crossref_task_record(
    spec: TaskSpec,
    item: dict[str, Any],
    query: str,
) -> dict[str, Any]:
    title_values = item.get("title") or []
    title = str(title_values[0] if title_values else "").strip()
    abstract = re.sub(
        r"<[^>]+>",
        " ",
        str(item.get("abstract") or ""),
    )
    abstract = re.sub(r"\s+", " ", abstract).strip()
    score, status, reasons = score_task_record(
        spec, title=title, abstract=abstract
    )
    doi = normalise_doi(item.get("DOI"))
    links = item.get("link") or []
    pdf_url = next(
        (
            str(link.get("URL") or "")
            for link in links
            if "pdf" in str(link.get("content-type") or "").casefold()
        ),
        "",
    )
    container = item.get("container-title") or []
    authors = item.get("author") or []
    author_names = [
        " ".join(
            value
            for value in (
                str(author.get("given") or "").strip(),
                str(author.get("family") or "").strip(),
            )
            if value
        )
        for author in authors[:3]
    ]
    publication_date = _crossref_date(item)
    return {
        "task_id": spec.task_id,
        "openalex_id": "",
        "paper_id": doi or str(item.get("URL") or title),
        "doi": doi,
        "title": title,
        "journal": str(container[0] if container else ""),
        "publication_date": publication_date,
        "year": publication_date[:4],
        "cited_by_count": item.get("is-referenced-by-count") or 0,
        "is_oa": bool(pdf_url),
        "oa_status": "crossref_pdf_link" if pdf_url else "",
        "pdf_url": pdf_url,
        "landing_url": str(item.get("URL") or ""),
        "has_abstract": bool(abstract),
        "abstract": abstract,
        "author_group_seed": "|".join(author_names),
        "task_relevance_score": score,
        "candidate_status": status,
        "candidate_reasons": "|".join(reasons),
        "matched_queries": query,
        "formal_inclusion_status": "not_assessed",
        "read_status": "not_read",
    }


def merge_task_records(
    rows: Iterable[dict[str, Any]],
) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for row in rows:
        key = row["doi"] or row["openalex_id"]
        if key not in merged:
            merged[key] = dict(row)
            continue
        queries = set(str(merged[key]["matched_queries"]).split("|"))
        queries.update(str(row["matched_queries"]).split("|"))
        if int(row["task_relevance_score"]) > int(
            merged[key]["task_relevance_score"]
        ):
            merged[key] = dict(row)
        merged[key]["matched_queries"] = "|".join(sorted(queries))
    return sorted(
        merged.values(),
        key=lambda row: (
            -int(row["task_relevance_score"]),
            -int(row["cited_by_count"]),
            str(row["publication_date"]),
            str(row["paper_id"]),
        ),
    )


def discover_task_candidates(
    spec: TaskSpec,
    *,
    queries: list[str] | None = None,
    per_page: int = 100,
    delay_seconds: float = 0.5,
    openalex_max_retries: int = 1,
) -> tuple[list[dict[str, Any]], dict[str, int], dict[str, str]]:
    selected_queries = queries or build_task_queries(spec)
    rows: list[dict[str, Any]] = []
    query_counts: dict[str, int] = {}
    query_errors: dict[str, str] = {}
    for query in selected_queries:
        try:
            works = fetch_openalex_query(
                query,
                per_page=per_page,
                max_retries=openalex_max_retries,
            )
        except (
            urllib.error.HTTPError,
            urllib.error.URLError,
            TimeoutError,
        ) as exc:
            openalex_error = f"{type(exc).__name__}: {exc}"
            try:
                crossref_items = fetch_crossref_query(
                    query, rows=per_page
                )
            except (
                urllib.error.HTTPError,
                urllib.error.URLError,
                TimeoutError,
            ) as fallback_exc:
                query_errors[query] = (
                    f"OpenAlex {openalex_error}; Crossref "
                    f"{type(fallback_exc).__name__}: {fallback_exc}"
                )
                continue
            query_counts[f"Crossref fallback: {query}"] = len(
                crossref_items
            )
            rows.extend(
                canonical_crossref_task_record(spec, item, query)
                for item in crossref_items
            )
        else:
            query_counts[f"OpenAlex: {query}"] = len(works)
            rows.extend(
                canonical_task_record(spec, work, query) for work in works
            )
        if delay_seconds:
            time.sleep(delay_seconds)
    return merge_task_records(rows), query_counts, query_errors


def build_task_availability_audit(
    spec: TaskSpec,
    records: list[dict[str, Any]],
    query_counts: dict[str, int],
    query_errors: dict[str, str] | None = None,
) -> dict[str, Any]:
    errors = dict(query_errors or {})
    status_counts = Counter(row["candidate_status"] for row in records)
    high_priority = [
        row
        for row in records
        if row["candidate_status"] == "high_priority_candidate"
    ]
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "task_id": spec.task_id,
        "task_spec_hash": compile_task_spec(spec).task_spec_hash,
        "source": "OpenAlex Works API metadata with Crossref fallback",
        "query_counts": query_counts,
        "query_errors": errors,
        "query_completion": (
            "partial_with_errors" if errors else "complete"
        ),
        "unique_metadata_records": len(records),
        "candidate_status_counts": dict(sorted(status_counts.items())),
        "high_priority_candidates": len(high_priority),
        "high_priority_with_open_pdf_metadata": sum(
            bool(row["pdf_url"]) for row in high_priority
        ),
        "high_priority_with_abstract": sum(
            bool(row["has_abstract"]) for row in high_priority
        ),
        "formal_task_freeze_allowed": False,
        "blocking_reasons": [
            "metadata candidates have not been read",
            "repeated target values and covariates have not been confirmed",
            "publisher supplements or author data availability is unknown",
            "paper-grouped modelling feasibility has not been tested",
        ] + (
            ["one or more metadata queries failed and require retry"]
            if errors
            else []
        ),
        "important_limit": (
            "This is a metadata availability audit and candidate "
            "prioritization output. It is not formal inclusion, extraction "
            "Gold, or evidence that the task is feasible."
        ),
    }


def write_task_discovery(
    output_dir: str | Path,
    records: list[dict[str, Any]],
    audit: dict[str, Any],
) -> None:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    metadata_path = output / "candidate_metadata.csv"
    if records:
        with metadata_path.open(
            "w", newline="", encoding="utf-8"
        ) as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    else:
        metadata_path.write_text("", encoding="utf-8")
    (output / "availability_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
