from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from solid_waste_lci_agent.corpus_discovery import (
    build_discovery_outputs,
    build_fulltext_requests,
    discover_candidates,
    normalise_doi,
    write_csv,
    write_fulltext_requests_markdown,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data/corpus/discovery/cementitious_v3_checkpoint"

SEARCH_QUERIES = [
    "bottom ash concrete compressive strength mix proportion experimental",
    "coal bottom ash mortar compressive strength replacement experimental",
    "marble waste concrete compressive strength mix proportion",
    "granite waste concrete compressive strength mix proportion",
    "ceramic waste concrete compressive strength replacement",
    "waste brick powder mortar compressive strength mixture",
    "foundry sand concrete compressive strength mix proportion",
    "paper sludge ash concrete compressive strength replacement",
    "palm oil fuel ash concrete compressive strength mix",
    "sugarcane bagasse ash concrete compressive strength mix",
    "ladle furnace slag concrete compressive strength replacement",
    "ferrochrome slag concrete compressive strength mix",
    "nickel slag concrete compressive strength mix",
    "copper tailings concrete compressive strength mixture",
    "iron ore tailings concrete compressive strength mixture",
    "gold mine tailings geopolymer compressive strength mix",
    "bauxite residue geopolymer compressive strength mixture",
    "municipal incineration bottom ash mortar compressive strength mix",
    "recycled fine aggregate mortar compressive strength mix",
    "construction demolition waste concrete compressive strength mixture",
    "waste glass powder mortar compressive strength mix",
    "phosphogypsum mortar compressive strength mix proportion",
    "sewage sludge ash mortar compressive strength mixture",
    "coal gangue geopolymer compressive strength mix proportion",
]

FORBIDDEN_METADATA = [
    ROOT / "data/corpus/discovery/cementitious_v1/candidate_metadata.csv",
    ROOT / "data/corpus/discovery/cementitious_v1/formal_cementitious_candidate_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v1/cementitious_extraction_development_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v1/screening_development_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v1/screening_validation_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v2/cementitious_adaptation_v2_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v2/cementitious_unseen_v2_manifest.csv",
    ROOT / "data/corpus/discovery/cementitious_v2_expansion/candidate_metadata.csv",
    ROOT / "data/corpus/discovery/cementitious_v2_expansion/unseen_open_pdf_recovery_manifest.csv",
    ROOT / "data/corpus/development_seed_manifest.csv",
    ROOT / "data/corpus/generic_extraction_benchmark_manifest.csv",
    ROOT / "data/corpus/formal_generic_evaluation_candidate_manifest.csv",
]


def _read(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    return list(csv.DictReader(path.open(encoding="utf-8-sig")))


def _forbidden_keys() -> tuple[set[str], set[str]]:
    paper_ids: set[str] = set()
    dois: set[str] = set()
    for path in FORBIDDEN_METADATA:
        for row in _read(path):
            paper_id = str(row.get("paper_id") or "").strip()
            doi = normalise_doi(row.get("doi") or paper_id)
            if paper_id:
                paper_ids.add(paper_id)
            if doi:
                dois.add(doi)
    return paper_ids, dois


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Discover a fresh, metadata-only cementitious checkpoint pool "
            "without reusing prior development, screening, adaptation or "
            "unseen-v2 papers."
        )
    )
    parser.add_argument("--target", type=int, default=400)
    parser.add_argument("--delay", type=float, default=0.5)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    records, query_counts = discover_candidates(
        SEARCH_QUERIES,
        delay_seconds=args.delay,
    )
    forbidden_paper_ids, forbidden_dois = _forbidden_keys()
    fresh = []
    exclusion_counts: Counter[str] = Counter()
    for row in records:
        paper_id = str(row.get("paper_id") or "").strip()
        doi = normalise_doi(row.get("doi") or paper_id)
        reasons = []
        if paper_id and paper_id in forbidden_paper_ids:
            reasons.append("paper_id")
        if doi and doi in forbidden_dois:
            reasons.append("doi")
        if reasons:
            for reason in reasons:
                exclusion_counts[f"forbidden_{reason}"] += 1
            continue
        fresh.append(row)
    outputs = build_discovery_outputs(
        fresh,
        query_counts,
        target=args.target,
    )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write_csv(outputs["selected"], OUTPUT / "candidate_metadata.csv")
    write_csv(outputs["oa_queue"], OUTPUT / "open_pdf_queue.csv")
    write_csv(outputs["manual_queue"], OUTPUT / "manual_fulltext_queue.csv")
    requests = build_fulltext_requests(
        outputs["manual_queue"],
        retrieved_at=outputs["audit"]["generated_at"],
    )
    write_csv(requests, OUTPUT / "fulltext_requests.csv")
    write_fulltext_requests_markdown(
        requests,
        OUTPUT / "fulltext_requests.md",
    )
    audit = {
        **outputs["audit"],
        "checkpoint_id": "cementitious_v3_sequential_checkpoint",
        "raw_unique_records_before_prior_role_exclusion": len(records),
        "fresh_records_after_prior_role_exclusion": len(fresh),
        "prior_role_exclusion_counts": dict(sorted(exclusion_counts.items())),
        "forbidden_files": [
            str(path.relative_to(ROOT))
            for path in FORBIDDEN_METADATA
            if path.exists()
        ],
        "selection_boundary": (
            "Metadata relevance and open-PDF availability only. These rows "
            "have not been read, human-included, used as Gold or processed "
            "by the extraction agent."
        ),
    }
    (OUTPUT / "search_audit.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0 if outputs["audit"]["selected_count"] >= args.target else 2


if __name__ == "__main__":
    raise SystemExit(main())
