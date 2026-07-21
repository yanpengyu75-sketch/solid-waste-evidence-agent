from __future__ import annotations

import argparse
import json
from pathlib import Path

from solid_waste_lci_agent.corpus_discovery import (
    build_fulltext_requests,
    build_discovery_outputs,
    discover_candidates,
    write_csv,
    write_fulltext_requests_markdown,
)


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a screening-only metadata pool for the 300-paper corpus."
    )
    parser.add_argument(
        "--output-dir",
        default="data/corpus/discovery/cementitious_v1",
    )
    parser.add_argument("--target", type=int, default=300)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = (ROOT / args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    records, query_counts = discover_candidates()
    outputs = build_discovery_outputs(
        records,
        query_counts,
        target=args.target,
    )
    write_csv(outputs["selected"], output_dir / "candidate_metadata.csv")
    write_csv(outputs["oa_queue"], output_dir / "open_pdf_queue.csv")
    write_csv(
        outputs["manual_queue"],
        output_dir / "manual_fulltext_queue.csv",
    )
    requests = build_fulltext_requests(
        outputs["manual_queue"],
        retrieved_at=outputs["audit"]["generated_at"],
    )
    write_csv(
        requests,
        output_dir / "paywalled_fulltext_requests.csv",
    )
    write_fulltext_requests_markdown(
        requests,
        output_dir / "paywalled_fulltext_requests.md",
    )
    (output_dir / "search_audit.json").write_text(
        json.dumps(outputs["audit"], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(outputs["audit"], ensure_ascii=False, indent=2))
    return 0 if outputs["audit"]["selected_count"] >= args.target else 2


if __name__ == "__main__":
    raise SystemExit(main())
