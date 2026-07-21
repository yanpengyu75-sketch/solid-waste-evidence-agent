from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from solid_waste_lci_agent.decision_benchmark import run_fixed_benchmark


ROOT = Path(__file__).resolve().parents[1]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Evaluate fixed-paper extraction, route-ranking, hotspot and "
            "engineering-decision fidelity."
        )
    )
    parser.add_argument(
        "--manifest",
        default="configs/fixed_paper_benchmark_v1.json",
    )
    parser.add_argument(
        "--output-dir",
        default="results/fixed_paper_benchmark_v1",
    )
    return parser.parse_args()


def ratio(exact: int, total: int) -> str:
    return "NA" if total == 0 else f"{exact / total:.6f}"


def write_case_csv(result: dict, path: Path) -> None:
    rows = []
    for case in result["case_results"]:
        agent = case["full_agent"]
        rows.append(
            {
                "case_id": case["case_id"],
                "status": agent["status"],
                "archetype": agent["archetype"],
                "decision_chain_available": agent["chain_available"],
                "field_exact": agent["field_exact"],
                "field_total": agent["field_total"],
                "field_exact_rate": ratio(
                    agent["field_exact"], agent["field_total"]
                ),
                "decision_exact": agent["decision_exact"],
                "decision_total": agent["decision_total"],
                "decision_exact_rate": ratio(
                    agent["decision_exact"], agent["decision_total"]
                ),
                "pairwise_exact": agent["pairwise_exact"],
                "pairwise_total": agent["pairwise_total"],
                "pairwise_rank_agreement": ratio(
                    agent["pairwise_exact"], agent["pairwise_total"]
                ),
                "hotspot_exact": agent["hotspot_exact"],
                "hotspot_total": agent["hotspot_total"],
                "hotspot_agreement": ratio(
                    agent["hotspot_exact"], agent["hotspot_total"]
                ),
                "evidence_verified": agent.get("evidence_verified", 0),
                "evidence_total": agent.get("evidence_total", 0),
                "failure_stage": agent.get("failure_stage"),
            }
        )
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def write_summary(result: dict, path: Path) -> None:
    aggregate = result["aggregate_full_agent"]
    coverage = aggregate["decision_chain_coverage"]
    lines = [
        "# Fixed paper benchmark v1",
        "",
        f"- Benchmark: `{result['benchmark_id']}`",
        f"- Agent commit: `{result['agent_code_commit']}`",
        (
            f"- Immutable artifacts: "
            f"{result['hash_verification']['passed']}/"
            f"{result['hash_verification']['total']} matched"
        ),
        (
            f"- End-to-end decision-chain coverage: "
            f"{coverage['covered']}/{coverage['total']}"
        ),
        (
            f"- Field exact match: {aggregate['field_exact']}/"
            f"{aggregate['field_total']} "
            f"({aggregate['field_exact_rate']:.1%}); covered cases "
            f"{aggregate['field_exact_rate_covered_cases']:.1%}"
        ),
        (
            f"- Top-decision agreement, counting unavailable cases as "
            f"failures: {aggregate['decision_exact']}/"
            f"{aggregate['decision_total']} "
            f"({aggregate['decision_exact_rate_including_unavailable']:.1%}); "
            f"covered cases "
            f"{aggregate['decision_exact_rate_covered_cases']:.1%}"
        ),
        (
            f"- Pairwise route-ranking agreement: "
            f"{aggregate['pairwise_exact']}/"
            f"{aggregate['pairwise_total']} "
            f"({aggregate['pairwise_rank_agreement']:.1%}); covered cases "
            f"{aggregate['pairwise_rank_agreement_covered_cases']:.1%}"
        ),
        (
            f"- Hotspot agreement: {aggregate['hotspot_exact']}/"
            f"{aggregate['hotspot_total']} "
            f"({aggregate['hotspot_agreement']:.1%}); covered cases "
            f"{aggregate['hotspot_agreement_covered_cases']:.1%}"
        ),
        "",
        "## Case outcomes",
        "",
    ]
    for case in result["case_results"]:
        agent = case["full_agent"]
        lines.extend(
            [
                f"### {case['case_id']}",
                "",
                (
                    f"- Status: `{agent['status']}`; route: "
                    f"`{agent['archetype']}`"
                ),
                (
                    f"- Chain available: "
                    f"`{str(agent['chain_available']).lower()}`"
                ),
                (
                    f"- Fields: {agent['field_exact']}/"
                    f"{agent['field_total']}"
                ),
                (
                    f"- Decisions: {agent['decision_exact']}/"
                    f"{agent['decision_total']}"
                ),
                (
                    f"- Pairwise rankings: {agent['pairwise_exact']}/"
                    f"{agent['pairwise_total']}"
                ),
                (
                    f"- Hotspots: {agent['hotspot_exact']}/"
                    f"{agent['hotspot_total']}"
                ),
                "",
            ]
        )
    lines.extend(
        [
            "## Interpretation",
            "",
            result["interpretation"]["supported"],
            "",
            result["interpretation"]["not_yet_supported"],
            "",
            "## Publication gate",
            "",
            (
                "The current three scored papers are retrospective development "
                "cases. Independent double annotation and repeated runs are "
                "still required before using these metrics as publication "
                "evidence of generalization."
            ),
            "",
        ]
    )
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    args = parse_args()
    manifest = (ROOT / args.manifest).resolve()
    output_dir = (ROOT / args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    result = run_fixed_benchmark(manifest, root=ROOT)
    json_path = output_dir / "benchmark_result.json"
    csv_path = output_dir / "case_metrics.csv"
    summary_path = output_dir / "SUMMARY.md"
    json_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_case_csv(result, csv_path)
    write_summary(result, summary_path)
    print(json.dumps(result["aggregate_full_agent"], indent=2))
    print(f"saved: {json_path}")
    print(f"saved: {csv_path}")
    print(f"saved: {summary_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
