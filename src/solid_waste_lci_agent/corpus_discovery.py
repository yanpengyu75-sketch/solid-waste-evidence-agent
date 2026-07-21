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


OPENALEX_URL = "https://api.openalex.org/works"

SEARCH_QUERIES = [
    "industrial waste concrete compressive strength experimental",
    "fly ash slag geopolymer concrete compressive strength mix",
    "steel slag concrete compressive strength replacement",
    "copper slag concrete compressive strength replacement",
    "red mud concrete compressive strength",
    "mine tailings concrete compressive strength",
    "waste glass concrete compressive strength replacement",
    "recycled aggregate concrete compressive strength mix",
    "municipal solid waste incineration ash concrete strength",
    "sewage sludge ash concrete compressive strength",
    "coal gangue concrete compressive strength",
    "phosphogypsum concrete compressive strength",
    "rice husk ash concrete compressive strength",
    "alkali activated waste binder compressive strength",
]

BINDER_TERMS = {
    "concrete",
    "mortar",
    "cement",
    "cementitious",
    "binder",
    "geopolymer",
    "alkali-activated",
    "alkali activated",
}
STRENGTH_TERMS = {
    "compressive strength",
    "mechanical strength",
    "strength development",
}
WASTE_TERMS = {
    "waste",
    "slag",
    "fly ash",
    "bottom ash",
    "red mud",
    "tailings",
    "gangue",
    "phosphogypsum",
    "recycled aggregate",
    "rice husk ash",
    "sewage sludge ash",
    "incineration ash",
    "waste glass",
}
EXPERIMENT_TERMS = {
    "mixture",
    "mix proportion",
    "replacement",
    "curing",
    "experimental",
    "specimen",
    "28-day",
    "28 day",
}
EXCLUDE_TERMS = {
    "review",
    "overview",
    "bibliometric",
    "scientometric",
    "meta-analysis",
    "systematic mapping",
    "state-of-the-art",
    "state of the art",
    "retracted",
    "withdrawn",
}
PREDICTION_ONLY_TERMS = {
    "machine learning",
    "deep learning",
    "artificial intelligence",
    "prediction",
    "predicting",
    "prediction model",
    "artificial neural network",
    "neural network",
    "gene expression programming",
    "soft computing",
    "data-driven model",
}
PURE_LCA_TERMS = {
    "life cycle assessment",
    "life-cycle assessment",
    "carbon footprint",
    "environmental impact assessment",
}
GEOTECHNICAL_TERMS = {
    "soil stabilization",
    "soil stabilisation",
    "cemented tailings backfill",
    "roadside support",
    "subgrade",
}
STRUCTURAL_OR_EXTREME_TERMS = {
    "concrete beam",
    "concrete column",
    "concrete slab",
    "axial performance",
    "post-fire",
    "fire resistance",
    "fire-resistant",
    "elevated temperature",
    "radiation shielding",
}

WASTE_CLASSES = [
    ("fly_ash", ("fly ash",)),
    ("steel_or_copper_slag", ("steel slag", "copper slag")),
    ("blast_furnace_slag", ("blast furnace slag", "ground granulated")),
    ("red_mud", ("red mud", "bauxite residue")),
    ("mine_tailings", ("tailings", "mine waste")),
    ("coal_gangue", ("coal gangue", "gangue")),
    ("waste_glass", ("waste glass", "glass powder")),
    ("recycled_aggregate", ("recycled aggregate", "demolition waste")),
    ("incineration_ash", ("incineration ash", "mswi", "bottom ash")),
    ("sewage_sludge_ash", ("sewage sludge ash", "sludge ash")),
    ("phosphogypsum", ("phosphogypsum",)),
    ("agricultural_ash", ("rice husk ash", "bagasse ash", "biomass ash")),
]


def reconstruct_abstract(index: dict[str, list[int]] | None) -> str:
    if not index:
        return ""
    positions = [
        (position, word)
        for word, values in index.items()
        for position in values
    ]
    return " ".join(word for _, word in sorted(positions))


def normalise_doi(value: str | None) -> str:
    doi = str(value or "").strip().lower()
    return re.sub(r"^https?://doi\.org/", "", doi)


def classify_waste(text: str) -> str:
    lower = text.lower()
    for label, terms in WASTE_CLASSES:
        if any(term in lower for term in terms):
            return label
    return "other_solid_waste"


def relevance_score(title: str, abstract: str) -> tuple[int, list[str]]:
    text = f"{title} {abstract}".lower()
    reasons: list[str] = []
    score = 0
    if any(term in text for term in BINDER_TERMS):
        score += 3
        reasons.append("cementitious_material")
    if any(term in text for term in STRENGTH_TERMS):
        score += 3
        reasons.append("strength_outcome")
    if any(term in text for term in WASTE_TERMS):
        score += 3
        reasons.append("solid_waste_input")
    if any(term in text for term in EXPERIMENT_TERMS):
        score += 2
        reasons.append("experimental_or_mix_context")
    if abstract:
        score += 1
        reasons.append("abstract_available")
    if any(term in title.lower() for term in EXCLUDE_TERMS):
        score -= 10
        reasons.append("review_or_bibliometric")
    if any(term in title.lower() for term in PREDICTION_ONLY_TERMS):
        score -= 6
        reasons.append("prediction_only_risk")
    return score, reasons


def screening_decision(
    title: str,
    abstract: str,
) -> tuple[str, list[str]]:
    title_lower = title.lower()
    text = f"{title} {abstract}".lower()
    exclusions: list[str] = []
    if any(term in title_lower for term in EXCLUDE_TERMS):
        exclusions.append("review_or_bibliometric")
    if any(term in title_lower for term in PREDICTION_ONLY_TERMS):
        exclusions.append("secondary_prediction_only")
    if any(term in title_lower for term in PURE_LCA_TERMS):
        exclusions.append("lca_only")
    if any(term in title_lower for term in GEOTECHNICAL_TERMS):
        exclusions.append("geotechnical_not_concrete_mix")
    if any(term in title_lower for term in STRUCTURAL_OR_EXTREME_TERMS):
        exclusions.append("structural_or_extreme_condition_focus")
    if exclusions:
        return "excluded_by_rule", exclusions
    if "compressive strength" not in text:
        return "backup", ["compressive_strength_not_explicit"]
    if not any(term in text for term in EXPERIMENT_TERMS):
        return "backup", ["mixture_or_curing_context_not_explicit"]
    return "candidate", ["original_mix_strength_screen"]


def fetch_openalex_query(
    query: str,
    *,
    per_page: int = 200,
    from_date: str = "2015-01-01",
    to_date: str = "2026-07-14",
    max_retries: int = 5,
) -> list[dict[str, Any]]:
    params = {
        "search": query,
        "filter": (
            f"type:article,from_publication_date:{from_date},"
            f"to_publication_date:{to_date}"
        ),
        "per-page": str(per_page),
    }
    url = f"{OPENALEX_URL}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "solid-waste-lci-agent-corpus-discovery/1.0"},
    )
    for attempt in range(max_retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return json.load(response)["results"]
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt >= max_retries:
                raise
            retry_after = exc.headers.get("Retry-After")
            delay = (
                float(retry_after)
                if retry_after and retry_after.isdigit()
                else min(60.0, 2.0 ** (attempt + 1))
            )
            time.sleep(delay)
    raise RuntimeError("OpenAlex retry loop exhausted")


def canonical_record(work: dict[str, Any], query: str) -> dict[str, Any]:
    title = str(work.get("display_name") or "").strip()
    abstract = reconstruct_abstract(work.get("abstract_inverted_index"))
    score, reasons = relevance_score(title, abstract)
    screening_status, screening_exclusions = screening_decision(
        title, abstract
    )
    primary = work.get("primary_location") or {}
    best_oa = work.get("best_oa_location") or {}
    source = primary.get("source") or {}
    open_access = work.get("open_access") or {}
    author_names = [
        str((item.get("author") or {}).get("display_name") or "")
        for item in (work.get("authorships") or [])
    ]
    doi = normalise_doi(work.get("doi"))
    pdf_url = best_oa.get("pdf_url") or primary.get("pdf_url") or ""
    landing_url = (
        best_oa.get("landing_page_url")
        or primary.get("landing_page_url")
        or work.get("doi")
        or work.get("id")
        or ""
    )
    text = f"{title} {abstract}"
    return {
        "openalex_id": work.get("id") or "",
        "paper_id": doi or str(work.get("id") or "").rsplit("/", 1)[-1],
        "doi": doi,
        "title": title,
        "journal": source.get("display_name") or "",
        "year": work.get("publication_year") or "",
        "publication_date": work.get("publication_date") or "",
        "waste_class": classify_waste(text),
        "relevance_score": score,
        "screening_reasons": "|".join(reasons),
        "cited_by_count": work.get("cited_by_count") or 0,
        "is_oa": bool(open_access.get("is_oa")),
        "oa_status": open_access.get("oa_status") or "",
        "pdf_url": pdf_url,
        "landing_url": landing_url,
        "has_abstract": bool(abstract),
        "abstract": abstract,
        "author_group_seed": "|".join(author_names[:3]),
        "matched_queries": query,
        "screening_status": (
            screening_status if score >= 9 else "backup"
        ),
        "screening_exclusions": "|".join(screening_exclusions),
    }


def merge_records(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    merged: dict[str, dict[str, Any]] = {}
    for record in records:
        key = record["doi"] or record["openalex_id"]
        if key not in merged:
            merged[key] = dict(record)
            continue
        queries = set(merged[key]["matched_queries"].split("|"))
        queries.update(record["matched_queries"].split("|"))
        combined_queries = "|".join(sorted(queries))
        if record["relevance_score"] > merged[key]["relevance_score"]:
            merged[key] = dict(record)
        merged[key]["matched_queries"] = combined_queries
    return sorted(
        merged.values(),
        key=lambda item: (
            -int(item["relevance_score"]),
            -int(item["cited_by_count"]),
            str(item["publication_date"]),
            str(item["paper_id"]),
        ),
    )


def discover_candidates(
    queries: Iterable[str] = SEARCH_QUERIES,
    *,
    delay_seconds: float = 1.0,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    records: list[dict[str, Any]] = []
    query_counts: dict[str, int] = {}
    for query in queries:
        works = fetch_openalex_query(query)
        query_counts[query] = len(works)
        records.extend(canonical_record(work, query) for work in works)
        if delay_seconds:
            time.sleep(delay_seconds)
    return merge_records(records), query_counts


def write_csv(rows: list[dict[str, Any]], path: str | Path) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        output.write_text("", encoding="utf-8")
        return
    with output.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def build_discovery_outputs(
    records: list[dict[str, Any]],
    query_counts: dict[str, int],
    *,
    target: int = 300,
) -> dict[str, Any]:
    candidates = [
        record for record in records
        if record["screening_status"] == "candidate"
    ]
    by_class: dict[str, list[dict[str, Any]]] = {}
    for record in candidates:
        by_class.setdefault(record["waste_class"], []).append(record)
    selected: list[dict[str, Any]] = []
    class_names = sorted(by_class)
    index = 0
    while len(selected) < target:
        added = False
        for waste_class in class_names:
            group = by_class[waste_class]
            if index < len(group):
                selected.append(group[index])
                added = True
                if len(selected) == target:
                    break
        if not added:
            break
        index += 1
    oa_queue = [record for record in selected if record["pdf_url"]]
    manual_queue = [record for record in selected if not record["pdf_url"]]
    return {
        "selected": selected,
        "oa_queue": oa_queue,
        "manual_queue": manual_queue,
        "audit": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": "OpenAlex Works API",
            "query_counts": query_counts,
            "unique_records": len(records),
            "screening_status_counts": dict(
                sorted(
                    Counter(
                        row["screening_status"] for row in records
                    ).items()
                )
            ),
            "high_relevance_candidates": len(candidates),
            "selected_target": target,
            "selected_count": len(selected),
            "selected_with_open_pdf": len(oa_queue),
            "selected_without_open_pdf": len(manual_queue),
            "waste_class_counts": dict(
                sorted(Counter(row["waste_class"] for row in selected).items())
            ),
            "important_limit": (
                "No-open-PDF means no open PDF was found in OpenAlex metadata; "
                "it does not prove that the article is legally paywalled."
            ),
            "eligibility_limit": (
                "Selected rows are title/abstract metadata candidates, not "
                "formally included corpus papers."
            ),
        },
    }


HIGH_PRIORITY_JOURNALS = {
    "Cement and Concrete Composites",
    "Cement and Concrete Research",
    "Construction and Building Materials",
    "Journal of Cleaner Production",
    "Journal of Hazardous Materials",
    "Resources, Conservation and Recycling",
    "Waste Management",
}


def build_fulltext_requests(
    manual_queue: list[dict[str, Any]],
    *,
    retrieved_at: str,
) -> list[dict[str, Any]]:
    requests = []
    for record in manual_queue:
        if (
            record["journal"] in HIGH_PRIORITY_JOURNALS
            and int(record["relevance_score"]) >= 11
        ):
            priority = "P1"
        elif int(record["relevance_score"]) >= 11:
            priority = "P2"
        else:
            priority = "P3"
        requests.append(
            {
                "priority": priority,
                "title": record["title"],
                "doi": record["doi"],
                "journal": record["journal"],
                "year": record["year"],
                "waste_class": record["waste_class"],
                "purpose": (
                    "screen for original mixture/process/curing data and "
                    "28-day compressive-strength records"
                ),
                "access_classification": "no_open_pdf_found_in_openalex",
                "access_evidence": (
                    f"OpenAlex metadata had no pdf_url on {retrieved_at}; "
                    f"oa_status={record['oa_status'] or 'not_reported'}"
                ),
                "landing_url": record["landing_url"],
                "requested_files": "article PDF; supplementary files if present",
                "request_status": "awaiting_user_download",
                "read_status": "not_read",
            }
        )
    return sorted(
        requests,
        key=lambda row: (
            row["priority"],
            -int(row["year"] or 0),
            row["title"],
        ),
    )


def write_fulltext_requests_markdown(
    rows: list[dict[str, Any]],
    path: str | Path,
) -> None:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Full-text requests",
        "",
        (
            "These papers have not been read. `No open PDF found` records an "
            "OpenAlex metadata result and does not by itself prove paywall "
            "status. The CSV in the same folder is the complete request list."
        ),
        "",
        f"- Total requests: {len(rows)}",
        f"- P1: {sum(row['priority'] == 'P1' for row in rows)}",
        f"- P2: {sum(row['priority'] == 'P2' for row in rows)}",
        f"- P3: {sum(row['priority'] == 'P3' for row in rows)}",
        "",
        "## P1 and P2 requests",
        "",
        "| Priority | Year | Journal | Title | DOI | Needed |",
        "|---|---:|---|---|---|---|",
    ]
    for row in rows:
        if row["priority"] == "P3":
            continue
        title = str(row["title"]).replace("|", "/")
        journal = str(row["journal"]).replace("|", "/")
        lines.append(
            f"| {row['priority']} | {row['year']} | {journal} | "
            f"{title} | {row['doi']} | article PDF + supplementary |"
        )
    lines.append("")
    output.write_text("\n".join(lines), encoding="utf-8")
