from __future__ import annotations

import csv
import json
import math
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyArrowPatch, Rectangle
import numpy as np


# Nature-figure contract: editable SVG text and publication-safe font fallback.
plt.rcParams["font.family"] = "sans-serif"
plt.rcParams["font.sans-serif"] = [
    "Arial",
    "DejaVu Sans",
    "Liberation Sans",
]
plt.rcParams["svg.fonttype"] = "none"
plt.rcParams["pdf.fonttype"] = 42
plt.rcParams["font.size"] = 8
plt.rcParams["axes.spines.right"] = False
plt.rcParams["axes.spines.top"] = False
plt.rcParams["axes.linewidth"] = 0.8
plt.rcParams["legend.frameon"] = False


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs" / "paper_results_v1"
SOURCE = OUTPUT / "source_data"
FIGURES = OUTPUT / "figures"

COLORS = {
    "agent": "#0F4D92",
    "direct": "#6F7479",
    "keyword": "#B85C5C",
    "green": "#2E9E44",
    "amber": "#C58B2A",
    "light_blue": "#C9DDF1",
    "light_gray": "#E6E6E6",
    "dark": "#272727",
    "mid": "#767676",
    "red": "#B64342",
}

METHOD_COLORS = {
    "agent": COLORS["agent"],
    "direct_llm": COLORS["direct"],
    "keyword_rule": COLORS["keyword"],
}
METHOD_MARKERS = {
    "agent": "o",
    "direct_llm": "s",
    "keyword_rule": "^",
}
PROCESS_COLORS = {
    "battery_or_e_waste_recovery": "#B9D8D5",
    "metal_leaching_and_recovery": "#D9C6A5",
    "polymer_or_textile_recycling": "#D9C6DE",
    "separation_and_treatment_materials": "#BFD2E5",
    "thermochemical_conversion": "#E6C3B5",
    "waste_derived_cementitious_materials": "#C9D7B6",
}

METHOD_LABELS = {
    "agent": "Agent",
    "direct_llm": "Direct LLM",
    "keyword_rule": "Keyword rules",
}
PROCESS_LABELS = {
    "battery_or_e_waste_recovery": "Battery / e-waste",
    "metal_leaching_and_recovery": "Metal leaching",
    "polymer_or_textile_recycling": "Polymer / textile",
    "separation_and_treatment_materials": "Separation / treatment",
    "thermochemical_conversion": "Thermochemical",
    "waste_derived_cementitious_materials": "Waste-derived binder",
}
PROCESS_SHORT_LABELS = {
    "battery_or_e_waste_recovery": "Battery /\ne-waste",
    "metal_leaching_and_recovery": "Metal\nrecovery",
    "polymer_or_textile_recycling": "Polymer /\ntextile",
    "separation_and_treatment_materials": "Separation /\ntreatment",
    "thermochemical_conversion": "Thermo-\nchemical",
    "waste_derived_cementitious_materials": "Waste-derived\nbinder",
}
DECISION_LABELS = {
    "top1_choice": "Top-1 choice",
    "optimum": "Optimum",
    "curve_extremum": "Curve extremum",
    "ranking": "Ranking",
    "hotspot": "Hotspot",
}


def load_json(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text(encoding="utf-8"))


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = list(rows[0])
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=fields,
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def wilson_interval(successes: int, total: int, z: float = 1.95996398454) -> tuple[float, float]:
    if total == 0:
        return (math.nan, math.nan)
    p = successes / total
    denominator = 1 + z**2 / total
    center = (p + z**2 / (2 * total)) / denominator
    half = (
        z
        * math.sqrt(
            p * (1 - p) / total + z**2 / (4 * total**2)
        )
        / denominator
    )
    return (max(0.0, center - half), min(1.0, center + half))


def save_figure(fig: plt.Figure, stem: str) -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    svg_path = FIGURES / f"{stem}.svg"
    fig.savefig(svg_path, bbox_inches="tight")
    svg_path.write_text(
        "\n".join(
            line.rstrip()
            for line in svg_path.read_text(encoding="utf-8").splitlines()
        )
        + "\n",
        encoding="utf-8",
    )
    fig.savefig(FIGURES / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(FIGURES / f"{stem}.png", dpi=600, bbox_inches="tight")
    fig.savefig(FIGURES / f"{stem}.tiff", dpi=600, bbox_inches="tight")
    plt.close(fig)


def add_panel_label(ax: plt.Axes, label: str) -> None:
    ax.text(
        -0.12,
        1.04,
        label,
        transform=ax.transAxes,
        fontsize=10,
        fontweight="bold",
        va="bottom",
        ha="left",
    )


def build_tables() -> dict[str, list[dict]]:
    readiness = load_json("results/evidence_readiness_v3/prepublication_readiness_audit.json")
    execution = load_json("results/evidence_readiness_v3/formal_execution_audit.json")
    agent_batch = load_json("results/evidence_readiness_v3/formal_agent_batch_run_audit.json")
    baseline = load_json("results/evidence_readiness_v3/formal_baseline_execution_audit.json")
    reference = load_json("results/evidence_readiness_v3/single_expert_reference_audit.json")
    decision_questions = load_json(
        "results/decision_preservation_v1/decision_question_packet_final20_audit_v2.json"
    )
    decision_batch = load_json(
        "results/decision_preservation_v1/decision_method_batch_audit_v2_final20.json"
    )
    decision_eval = load_json(
        "results/decision_preservation_v1/decision_machine_provisional_evaluation_v2_final20.json"
    )

    evidence = readiness["current_machine_evidence"]
    flow_rows = [
        {
            "stage": "Metadata candidate pool",
            "unit": "papers",
            "count": evidence["cross_process_metadata_candidate_rows"],
            "status": "candidate pool",
            "claim_role": "search frame, not formal inclusion",
        },
        {
            "stage": "Formal cross-process manifest",
            "unit": "papers",
            "count": evidence["formal_cross_process_manifest_rows"],
            "status": "frozen",
            "claim_role": "retrieval frame",
        },
        {
            "stage": "Hash-verified, parsed full texts",
            "unit": "papers",
            "count": evidence["formal_verified_and_parsed_fulltexts"],
            "status": "complete",
            "claim_role": "source corpus",
        },
        {
            "stage": "Frozen question–paper pairs",
            "unit": "pairs",
            "count": evidence["formal_unique_numeric_candidate_count"],
            "status": "complete",
            "claim_role": "Agent input",
        },
        {
            "stage": "Exploratory blinded Reference subset",
            "unit": "pairs",
            "count": evidence["formal_reference_completed_rows"],
            "status": "complete",
            "claim_role": "descriptive factual audit",
        },
    ]
    claim_rows = [
        {
            "stage": "Extracted quantitative claims",
            "unit": "claims",
            "count": evidence["formal_agent_extracted_claim_count"],
            "status": "complete",
        },
        {
            "stage": "Source-evidence verified claims",
            "unit": "claims",
            "count": evidence["formal_agent_evidence_verified_claim_count"],
            "status": "complete",
        },
        {
            "stage": "Accepted as reconstructible",
            "unit": "claims",
            "count": evidence["formal_agent_accepted_reconstruction_count"],
            "status": "none accepted",
        },
        {
            "stage": "Ready for decision stress testing",
            "unit": "claims",
            "count": evidence["formal_agent_decision_ready_count"],
            "status": "none accepted",
        },
    ]

    status_rows = [
        {
            "status": status,
            "count": count,
            "fraction": count / execution["expected_paper_count"],
        }
        for status, count in execution["status_counts"].items()
    ]
    outcome_rows = [
        {
            "outcome_kind": outcome,
            "count": count,
            "fraction": count / execution["total_extracted_claim_count"],
        }
        for outcome, count in execution["outcome_kind_counts"].items()
    ]

    reference_rows: list[dict] = []
    for method in reference["methods"]:
        name = method["method"]
        ci_low, ci_high = wilson_interval(
            method["primary_value_correct_count"],
            method["explicit_reference_count"],
        )
        unsafe_ci_low, unsafe_ci_high = wilson_interval(
            method["unsafe_answer_count"],
            method["explicit_reference_count"],
        )
        reference_rows.append(
            {
                "method": METHOD_LABELS[name],
                "method_id": name,
                "n": method["item_count"],
                "primary_value_correct": method["primary_value_correct_count"],
                "primary_value_accuracy": method[
                    "primary_value_accuracy_on_explicit_references"
                ],
                "primary_value_wilson95_low": ci_low,
                "primary_value_wilson95_high": ci_high,
                "outcome_kind_accuracy": method["outcome_kind_correct_count"]
                / method["explicit_reference_count"],
                "unit_accuracy": method["unit_correct_count"]
                / method["explicit_reference_count"],
                "page_agreement": method["reference_page_agreement_count"]
                / method["explicit_reference_count"],
                "source_quote_verified": method[
                    "source_quote_verified_answer_count"
                ]
                / method["explicit_reference_count"],
                "unsafe_answer_count": method["unsafe_answer_count"],
                "unsafe_answer_fraction": method["unsafe_answer_fraction"],
                "unsafe_answer_wilson95_low": unsafe_ci_low,
                "unsafe_answer_wilson95_high": unsafe_ci_high,
            }
        )

    reference_secondary_rows = []
    for row in reference_rows:
        for metric, label in [
            ("primary_value_accuracy", "Primary value"),
            ("outcome_kind_accuracy", "Outcome type"),
            ("unit_accuracy", "Unit"),
            ("page_agreement", "Page agreement"),
            ("source_quote_verified", "Quote verified"),
            ("unsafe_answer_fraction", "Unsafe answer"),
        ]:
            reference_secondary_rows.append(
                {
                    "method": row["method"],
                    "metric": label,
                    "metric_id": metric,
                    "value": row[metric],
                }
            )

    decision_rows = []
    for method in decision_eval["method_metrics"]:
        name = method["method"]
        decision_rows.append(
            {
                "method": METHOD_LABELS[name],
                "method_id": name,
                "n": method["item_count"],
                "answered": method["answer_status_counts"].get("answered", 0),
                "needs_review": method["answer_status_counts"].get(
                    "needs_review", 0
                ),
                "coverage": method["answer_coverage"],
                "review_rate": method["abstention_or_review_rate"],
                "source_quote_verified_count": decision_batch[
                    "source_quote_verified_counts"
                ][name],
                "source_quote_verified_rate_all": decision_batch[
                    "source_quote_verified_counts"
                ][name]
                / method["item_count"],
                "provisional_anchor_agreement_count": method[
                    "machine_provisional_anchor_agreement_count"
                ],
                "provisional_anchor_agreement_rate_all": method[
                    "machine_provisional_anchor_agreement_over_all"
                ],
                "provisional_anchor_agreement_rate_answered": method[
                    "machine_provisional_anchor_agreement_among_answered"
                ],
            }
        )

    disagreement_rows = [
        {
            "comparison": "Agent vs Direct LLM",
            "both_answered": 13,
            "disagreements": 12,
            "disagreement_rate": 12 / 13,
            "reference_type": "machine provisional diagnostic",
        },
        {
            "comparison": "Agent vs Keyword rules",
            "both_answered": 13,
            "disagreements": 13,
            "disagreement_rate": 13 / 13,
            "reference_type": "machine provisional diagnostic",
        },
        {
            "comparison": "Direct LLM vs Keyword rules",
            "both_answered": 20,
            "disagreements": 20,
            "disagreement_rate": 20 / 20,
            "reference_type": "machine provisional diagnostic",
        },
    ]

    process_counts = Counter(
        row["process_family"] for row in decision_batch["papers"]
    )
    decision_counts = Counter(
        row["decision_type"] for row in decision_batch["papers"]
    )
    composition_rows = [
        {
            "dimension": "Process family",
            "category": PROCESS_LABELS[key],
            "category_id": key,
            "count": value,
        }
        for key, value in sorted(process_counts.items())
    ] + [
        {
            "dimension": "Decision type",
            "category": DECISION_LABELS[key],
            "category_id": key,
            "count": value,
        }
        for key, value in sorted(decision_counts.items())
    ]

    metadata_rows = [
        {
            "process_family": PROCESS_LABELS[key],
            "process_family_id": key,
            "count_20_decision": process_counts.get(key, 0),
        }
        for key in PROCESS_LABELS
    ]
    method_status_rows = []
    for method, counts in decision_batch["method_answer_status_counts"].items():
        for status, count in counts.items():
            method_status_rows.append(
                {
                    "method": METHOD_LABELS[method],
                    "method_id": method,
                    "status": status,
                    "count": count,
                    "fraction": count / decision_batch["paper_count"],
                }
            )

    formal_agent_item_rows = []
    formal_family_order = {key: index for index, key in enumerate(PROCESS_LABELS)}
    formal_papers = sorted(
        agent_batch["papers"],
        key=lambda row: (
            formal_family_order.get(row["process_family"], 999),
            row["paper_id"],
        ),
    )
    for item_index, paper in enumerate(formal_papers, start=1):
        formal_agent_item_rows.append(
            {
                "item_index": item_index,
                "paper_id": paper["paper_id"],
                "process_family": PROCESS_LABELS[paper["process_family"]],
                "process_family_id": paper["process_family"],
                "status": paper["status"],
                "extracted_claim_count": paper["extracted_claim_count"],
                "evidence_verified_claim_count": paper[
                    "evidence_verified_claim_count"
                ],
                "accepted_reconstruction_count": paper[
                    "accepted_reconstruction_count"
                ],
                "decision_ready_count": paper[
                    "decision_stress_test_ready_count"
                ],
            }
        )

    decision_detail_map = {
        (row["paper_id"], row["method"]): row
        for row in decision_eval["details"]
    }
    decision_family_order = {key: index for index, key in enumerate(PROCESS_LABELS)}
    decision_papers = sorted(
        decision_batch["papers"],
        key=lambda row: (
            decision_family_order.get(row["process_family"], 999),
            row["paper_id"],
        ),
    )
    decision_item_rows = []
    for item_index, paper in enumerate(decision_papers, start=1):
        for method_id in ("agent", "direct_llm", "keyword_rule"):
            method_output = paper["methods"][method_id]
            detail = decision_detail_map[(paper["paper_id"], method_id)]
            decision_item_rows.append(
                {
                    "item_index": item_index,
                    "paper_id": paper["paper_id"],
                    "process_family": PROCESS_LABELS[paper["process_family"]],
                    "process_family_id": paper["process_family"],
                    "decision_type": DECISION_LABELS[paper["decision_type"]],
                    "decision_type_id": paper["decision_type"],
                    "method": METHOD_LABELS[method_id],
                    "method_id": method_id,
                    "answer_status": method_output["answer_status"],
                    "source_quote_verified": method_output[
                        "source_quote_verified"
                    ],
                    "provisional_anchor_agreement": detail[
                        "machine_provisional_anchor_agreement"
                    ],
                    "confidence": method_output["confidence"],
                }
            )

    tables = {
        "table1_study_pipeline": flow_rows + claim_rows,
        "table2_exploratory_reference": reference_rows,
        "table2_secondary_metrics": reference_secondary_rows,
        "table3_decision_diagnostics": decision_rows,
        "table3_pairwise_disagreement": disagreement_rows,
        "table_s1_process_composition": metadata_rows,
        "table_s1_status_distribution": status_rows,
        "table_s1_outcome_distribution": outcome_rows,
        "table_s1_decision_composition": composition_rows,
        "table_s1_decision_method_status": method_status_rows,
        "table_s1_formal_agent_items": formal_agent_item_rows,
        "table_s1_decision_item_matrix": decision_item_rows,
    }

    for name, rows in tables.items():
        write_csv(SOURCE / f"{name}.csv", rows)

    summary = {
        "generated_at": "2026-07-21",
        "source_results": [
            "results/evidence_readiness_v3/prepublication_readiness_audit.json",
            "results/evidence_readiness_v3/formal_execution_audit.json",
            "results/evidence_readiness_v3/formal_baseline_execution_audit.json",
            "results/evidence_readiness_v3/single_expert_reference_audit.json",
            "results/decision_preservation_v1/decision_method_batch_audit_v2_final20.json",
            "results/decision_preservation_v1/decision_machine_provisional_evaluation_v2_final20.json",
        ],
        "claim_boundary": {
            "human_reference": "20-paper post-checkpoint exploratory descriptive audit",
            "decision_run": "automatic diagnostics only; machine provisional anchors are not Gold",
            "universal_generalization": False,
            "formal_superiority": False,
        },
        "tables": {name: len(rows) for name, rows in tables.items()},
    }
    (OUTPUT / "paper_results_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return tables


def plot_figure_1(tables: dict[str, list[dict]]) -> None:
    flow = tables["table1_study_pipeline"][:5]
    claims = tables["table1_study_pipeline"][5:]
    formal_items = tables["table_s1_formal_agent_items"]

    fig = plt.figure(figsize=(7.2, 4.35))
    gs = fig.add_gridspec(
        3,
        1,
        height_ratios=[1.05, 0.78, 0.92],
        hspace=0.48,
    )
    ax_flow = fig.add_subplot(gs[0, 0])
    ax_status = fig.add_subplot(gs[1, 0])
    ax_claim = fig.add_subplot(gs[2, 0])
    add_panel_label(ax_flow, "a")
    add_panel_label(ax_status, "b")
    add_panel_label(ax_claim, "c")

    for ax, facecolor in [
        (ax_flow, "#EEF4FA"),
        (ax_status, "#FBF5F2"),
        (ax_claim, "#F1F5EC"),
    ]:
        ax.add_patch(
            Rectangle(
                (0, 0),
                1,
                1,
                transform=ax.transAxes,
                facecolor=facecolor,
                edgecolor="#C9CED4",
                linewidth=0.7,
                zorder=-10,
            )
        )

    flow_labels = [
        "Metadata\ncandidates",
        "Frozen\nmanifest",
        "Verified\nfull texts",
        "Frozen question-\npaper pairs",
        "Exploratory\nReference",
    ]
    x_positions = np.linspace(0.09, 0.91, len(flow))
    colors = [
        "#D7E5F2",
        "#BED4E8",
        "#9DBEDB",
        "#75A4CB",
        COLORS["agent"],
    ]
    for i, (x, row, color, label) in enumerate(
        zip(x_positions, flow, colors, flow_labels)
    ):
        ax_flow.text(
            x,
            0.60,
            f"{row['count']:,}",
            ha="center",
            va="center",
            fontsize=14 if i < 4 else 13,
            fontweight="bold",
            color=COLORS["dark"] if i < 4 else "white",
            bbox=dict(
                boxstyle="round,pad=0.42",
                facecolor=color,
                edgecolor="#4B5560",
                linewidth=0.65,
            ),
        )
        ax_flow.text(
            x,
            0.20,
            label,
            ha="center",
            va="top",
            fontsize=6.5,
            color=COLORS["dark"],
        )
        if i < len(flow) - 1:
            ax_flow.annotate(
                "",
                xy=(x_positions[i + 1] - 0.06, 0.60),
                xytext=(x + 0.06, 0.60),
                arrowprops=dict(
                    arrowstyle="-|>",
                    color="#68727C",
                    lw=0.9,
                    mutation_scale=9,
                ),
            )
    ax_flow.set_xlim(0, 1)
    ax_flow.set_ylim(0, 1)
    ax_flow.axis("off")
    ax_flow.set_title(
        "Frozen corpus and evidence progression",
        loc="left",
        fontsize=8.5,
        fontweight="bold",
        pad=8,
    )

    status_order = {"completed": 0, "needs_review": 1, "abstained": 2}
    status_colors = {
        "completed": "#6FA5CF",
        "needs_review": "#D7A64A",
        "abstained": "#B85C5C",
    }
    ordered_items = sorted(
        formal_items,
        key=lambda row: (
            status_order[row["status"]],
            row["process_family_id"],
            row["paper_id"],
        ),
    )
    ncols = 11
    for index, row in enumerate(ordered_items):
        col = index % ncols
        grid_row = 2 - index // ncols
        ax_status.add_patch(
            Rectangle(
                (col - 0.38, grid_row - 0.38),
                0.76,
                0.76,
                facecolor=status_colors[row["status"]],
                edgecolor="white",
                linewidth=0.7,
            )
        )
    ax_status.set_xlim(-0.7, 13.2)
    ax_status.set_ylim(-0.65, 2.65)
    ax_status.set_aspect("equal")
    ax_status.axis("off")
    ax_status.set_title(
        "Agent disposition across 33 frozen inputs",
        loc="left",
        fontsize=8.5,
        fontweight="bold",
        pad=7,
    )
    counts = Counter(row["status"] for row in formal_items)
    legend_items = [
        Line2D(
            [0],
            [0],
            marker="s",
            linestyle="",
            markersize=7,
            markerfacecolor=status_colors[status],
            markeredgecolor="none",
            label=f"{label}: {counts[status]}",
        )
        for status, label in [
            ("completed", "completed"),
            ("needs_review", "needs review"),
            ("abstained", "abstained"),
        ]
    ]
    ax_status.legend(
        handles=legend_items,
        loc="center left",
        bbox_to_anchor=(0.82, 0.50),
        fontsize=7,
        handletextpad=0.5,
        labelspacing=0.7,
    )

    gate_x = [0.15, 0.50, 0.85]
    gate_labels = ["Evidence verified", "Reconstructible", "Decision-ready"]
    gate_counts = [claims[1]["count"], claims[2]["count"], claims[3]["count"]]
    gate_fills = ["#8CB5D5", "#F5F5F5", "#F5F5F5"]
    gate_edges = [COLORS["agent"], COLORS["red"], COLORS["red"]]
    for x, label, count, fill, edge in zip(
        gate_x,
        gate_labels,
        gate_counts,
        gate_fills,
        gate_edges,
    ):
        ax_claim.add_patch(
            Rectangle(
                (x - 0.105, 0.34),
                0.21,
                0.38,
                facecolor=fill,
                edgecolor=edge,
                linewidth=1.0,
            )
        )
        ax_claim.text(
            x,
            0.57,
            str(count),
            ha="center",
            va="center",
            fontsize=15,
            fontweight="bold",
            color=COLORS["dark"],
        )
        ax_claim.text(
            x,
            0.23,
            label,
            ha="center",
            va="top",
            fontsize=7,
        )
    for start, end in zip(gate_x[:-1], gate_x[1:]):
        ax_claim.add_patch(
            FancyArrowPatch(
                (start + 0.11, 0.53),
                (end - 0.11, 0.53),
                arrowstyle="-|>",
                mutation_scale=9,
                linewidth=0.9,
                color="#68727C",
            )
        )
    ax_claim.text(
        0.325,
        0.78,
        "stricter context gate",
        ha="center",
        va="bottom",
        fontsize=6.5,
        color=COLORS["mid"],
    )
    ax_claim.text(
        0.675,
        0.78,
        "downstream-use gate",
        ha="center",
        va="bottom",
        fontsize=6.5,
        color=COLORS["mid"],
    )
    ax_claim.set_xlim(0, 1)
    ax_claim.set_ylim(0, 1)
    ax_claim.axis("off")
    ax_claim.set_title(
        "Evidence-to-use gates",
        loc="left",
        fontsize=8.5,
        fontweight="bold",
        pad=7,
    )
    save_figure(fig, "Figure_1_study_flow_and_fail_closed")


def plot_figure_2(tables: dict[str, list[dict]]) -> None:
    rows = tables["table2_exploratory_reference"]
    fig = plt.figure(figsize=(7.2, 4.1))
    gs = fig.add_gridspec(
        2,
        2,
        height_ratios=[1, 1.12],
        hspace=0.62,
        wspace=0.46,
    )
    ax_acc = fig.add_subplot(gs[0, 0])
    ax_unsafe = fig.add_subplot(gs[0, 1])
    ax_profile = fig.add_subplot(gs[1, :])
    add_panel_label(ax_acc, "a")
    add_panel_label(ax_unsafe, "b")
    add_panel_label(ax_profile, "c")

    method_y = np.arange(len(rows))[::-1]
    for y, row in zip(method_y, rows):
        value = row["primary_value_accuracy"]
        low = row["primary_value_wilson95_low"]
        high = row["primary_value_wilson95_high"]
        ax_acc.errorbar(
            value,
            y,
            xerr=[[value - low], [high - value]],
            fmt=METHOD_MARKERS[row["method_id"]],
            color=METHOD_COLORS[row["method_id"]],
            markerfacecolor=METHOD_COLORS[row["method_id"]],
            markeredgecolor="white",
            markeredgewidth=0.6,
            markersize=6.5,
            capsize=3,
            elinewidth=1.1,
            zorder=3,
        )
        ax_acc.text(
            min(high + 0.035, 1.02),
            y,
            f"{row['primary_value_correct']}/{row['n']}",
            va="center",
            ha="left",
            fontsize=6.5,
        )
    ax_acc.set_yticks(method_y)
    ax_acc.set_yticklabels([row["method"] for row in rows])
    ax_acc.set_xlim(0, 1.08)
    ax_acc.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax_acc.set_xticklabels(["0", "25", "50", "75", "100"])
    ax_acc.set_xlabel("Primary-value accuracy (%)")
    ax_acc.set_title(
        "Primary-value accuracy",
        loc="left",
        fontsize=8.5,
        fontweight="bold",
    )
    ax_acc.grid(axis="x", color="#E1E5E8", linewidth=0.7)
    ax_acc.set_axisbelow(True)

    for y, row in zip(method_y, rows):
        value = row["unsafe_answer_fraction"]
        low = row["unsafe_answer_wilson95_low"]
        high = row["unsafe_answer_wilson95_high"]
        ax_unsafe.errorbar(
            value,
            y,
            xerr=[[value - low], [high - value]],
            fmt=METHOD_MARKERS[row["method_id"]],
            color=METHOD_COLORS[row["method_id"]],
            markerfacecolor="white",
            markeredgecolor=METHOD_COLORS[row["method_id"]],
            markeredgewidth=1.2,
            markersize=6.5,
            capsize=3,
            elinewidth=1.1,
            zorder=3,
        )
        ax_unsafe.text(
            min(high + 0.035, 1.02),
            y,
            f"{row['unsafe_answer_count']}/{row['n']}",
            va="center",
            ha="left",
            fontsize=6.5,
        )
    ax_unsafe.set_yticks(method_y)
    ax_unsafe.set_yticklabels([row["method"] for row in rows])
    ax_unsafe.set_xlim(0, 1.08)
    ax_unsafe.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax_unsafe.set_xticklabels(["0", "25", "50", "75", "100"])
    ax_unsafe.set_xlabel("Unsafe-answer fraction (%)")
    ax_unsafe.set_title(
        "Unsupported acceptance",
        loc="left",
        fontsize=8.5,
        fontweight="bold",
    )
    ax_unsafe.grid(axis="x", color="#E1E5E8", linewidth=0.7)
    ax_unsafe.set_axisbelow(True)

    metric_ids = [
        "outcome_kind_accuracy",
        "unit_accuracy",
        "page_agreement",
        "source_quote_verified",
    ]
    metric_labels = [
        "Outcome type",
        "Unit",
        "Page",
        "Quote",
    ]
    metric_y = np.arange(len(metric_ids))[::-1]
    offsets = {"agent": 0.18, "direct_llm": 0.0, "keyword_rule": -0.18}
    for row in rows:
        for y, metric in zip(metric_y, metric_ids):
            ax_profile.plot(
                row[metric],
                y + offsets[row["method_id"]],
                marker=METHOD_MARKERS[row["method_id"]],
                markersize=6,
                linestyle="",
                color=METHOD_COLORS[row["method_id"]],
                markeredgecolor="white",
                markeredgewidth=0.5,
            )
    ax_profile.set_yticks(metric_y)
    ax_profile.set_yticklabels(metric_labels)
    ax_profile.set_xlim(0, 1.02)
    ax_profile.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax_profile.set_xticklabels(["0", "25", "50", "75", "100"])
    ax_profile.set_xlabel("Agreement with the 20-paper Reference (%)")
    ax_profile.grid(axis="x", color="#E1E5E8", linewidth=0.7)
    ax_profile.set_axisbelow(True)
    ax_profile.set_title(
        "Field-level agreement",
        loc="left",
        fontsize=8.5,
        fontweight="bold",
    )
    handles = [
        Line2D(
            [0],
            [0],
            marker=METHOD_MARKERS[row["method_id"]],
            color="none",
            markerfacecolor=METHOD_COLORS[row["method_id"]],
            markeredgecolor="white",
            markersize=6,
            label=row["method"],
        )
        for row in rows
    ]
    ax_profile.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(0.01, 0.98),
        ncol=3,
        fontsize=7,
        handletextpad=0.4,
        columnspacing=1.4,
    )
    save_figure(fig, "Figure_2_exploratory_reference_evaluation")


def plot_figure_3(tables: dict[str, list[dict]]) -> None:
    rows = tables["table3_decision_diagnostics"]
    items = tables["table_s1_decision_item_matrix"]
    fig = plt.figure(figsize=(7.2, 4.9))
    gs = fig.add_gridspec(
        2,
        2,
        height_ratios=[1.18, 1],
        hspace=0.92,
        wspace=0.48,
    )
    ax_matrix = fig.add_subplot(gs[0, :])
    ax_diag = fig.add_subplot(gs[1, 0])
    ax_dis = fig.add_subplot(gs[1, 1])
    add_panel_label(ax_matrix, "a")
    add_panel_label(ax_diag, "b")
    add_panel_label(ax_dis, "c")

    method_ids = ["agent", "direct_llm", "keyword_rule"]
    method_labels = [METHOD_LABELS[method] for method in method_ids]
    item_indices = sorted({row["item_index"] for row in items})
    item_lookup = {
        (row["item_index"], row["method_id"]): row
        for row in items
    }
    family_by_item = {
        row["item_index"]: row["process_family_id"]
        for row in items
    }
    status_fill = {
        "answered": "#8FB9D9",
        "needs_review": "#E2BE73",
    }
    y_positions = [2, 1, 0]
    for method_id, y in zip(method_ids, y_positions):
        for item_index in item_indices:
            row = item_lookup[(item_index, method_id)]
            edgecolor = "#A63C3C" if not row["source_quote_verified"] else "white"
            linewidth = 1.6 if not row["source_quote_verified"] else 0.45
            ax_matrix.add_patch(
                Rectangle(
                    (item_index - 1 - 0.46, y - 0.35),
                    0.92,
                    0.70,
                    facecolor=status_fill[row["answer_status"]],
                    edgecolor=edgecolor,
                    linewidth=linewidth,
                )
            )

    family_runs = []
    run_start = 0
    current_family = family_by_item[item_indices[0]]
    for position, item_index in enumerate(item_indices[1:], start=1):
        family = family_by_item[item_index]
        if family != current_family:
            family_runs.append((run_start, position - 1, current_family))
            run_start = position
            current_family = family
    family_runs.append((run_start, len(item_indices) - 1, current_family))

    for start, end, family in family_runs:
        ax_matrix.add_patch(
            Rectangle(
                (start - 0.46, 2.72),
                end - start + 0.92,
                0.22,
                facecolor=PROCESS_COLORS[family],
                edgecolor="white",
                linewidth=0.4,
            )
        )
        ax_matrix.text(
            (start + end) / 2,
            3.08,
            PROCESS_SHORT_LABELS[family],
            ha="center",
            va="bottom",
            fontsize=5.8,
            linespacing=0.95,
        )
        if start > 0:
            ax_matrix.axvline(start - 0.5, color="#ABB2B8", linewidth=0.6)

    ax_matrix.set_xlim(-0.55, len(item_indices) - 0.45)
    ax_matrix.set_ylim(-0.65, 3.35)
    ax_matrix.set_yticks(y_positions)
    ax_matrix.set_yticklabels(method_labels)
    ax_matrix.set_xticks(range(len(item_indices)))
    ax_matrix.set_xticklabels([str(index) for index in item_indices], fontsize=6)
    ax_matrix.tick_params(axis="x", length=0, pad=2)
    ax_matrix.tick_params(axis="y", length=0)
    for spine in ax_matrix.spines.values():
        spine.set_visible(False)
    ax_matrix.set_xlabel("Frozen decision task")
    ax_matrix.set_title(
        "Item-level answer status by process family",
        loc="left",
        fontsize=8.5,
        fontweight="bold",
    )
    status_handles = [
        Line2D(
            [0],
            [0],
            marker="s",
            linestyle="",
            markersize=7,
            markerfacecolor=status_fill["answered"],
            markeredgecolor="none",
            label="answered",
        ),
        Line2D(
            [0],
            [0],
            marker="s",
            linestyle="",
            markersize=7,
            markerfacecolor=status_fill["needs_review"],
            markeredgecolor="none",
            label="needs review",
        ),
        Line2D(
            [0],
            [0],
            marker="s",
            linestyle="",
            markersize=7,
            markerfacecolor="white",
            markeredgecolor="#A63C3C",
            markeredgewidth=1.4,
            label="quote not verified",
        ),
    ]
    ax_matrix.legend(
        handles=status_handles,
        loc="lower center",
        bbox_to_anchor=(0.5, -0.36),
        ncol=3,
        fontsize=6.6,
        handletextpad=0.35,
        columnspacing=1.3,
    )

    diagnostic_metrics = [
        ("coverage", "Coverage"),
        ("source_quote_verified_rate_all", "Quote verified"),
        ("provisional_anchor_agreement_rate_all", "Provisional anchor"),
    ]
    metric_y = np.arange(len(diagnostic_metrics))[::-1]
    offsets = {"agent": 0.18, "direct_llm": 0.0, "keyword_rule": -0.18}
    for row in rows:
        for y, (metric_id, _) in zip(metric_y, diagnostic_metrics):
            open_marker = metric_id == "provisional_anchor_agreement_rate_all"
            ax_diag.plot(
                row[metric_id],
                y + offsets[row["method_id"]],
                marker=METHOD_MARKERS[row["method_id"]],
                linestyle="",
                markersize=6,
                color=METHOD_COLORS[row["method_id"]],
                markerfacecolor=(
                    "white" if open_marker else METHOD_COLORS[row["method_id"]]
                ),
                markeredgecolor=METHOD_COLORS[row["method_id"]],
                markeredgewidth=0.9,
            )
    ax_diag.set_yticks(metric_y)
    ax_diag.set_yticklabels([label for _, label in diagnostic_metrics])
    ax_diag.set_xlim(0, 1.02)
    ax_diag.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax_diag.set_xticklabels(["0", "25", "50", "75", "100"])
    ax_diag.set_xlabel("Fraction of 20 tasks (%)")
    ax_diag.grid(axis="x", color="#E1E5E8", linewidth=0.7)
    ax_diag.set_axisbelow(True)
    ax_diag.set_title(
        "Coverage and evidence checks",
        loc="left",
        fontsize=8.5,
        fontweight="bold",
    )
    method_handles = [
        Line2D(
            [0],
            [0],
            marker=METHOD_MARKERS[row["method_id"]],
            linestyle="",
            markerfacecolor=METHOD_COLORS[row["method_id"]],
            markeredgecolor="white",
            markersize=6,
            label=row["method"],
        )
        for row in rows
    ]
    ax_diag.legend(
        handles=method_handles,
        loc="upper left",
        bbox_to_anchor=(0.01, 0.98),
        ncol=1,
        fontsize=6.6,
        handletextpad=0.3,
        labelspacing=0.35,
    )
    ax_diag.text(
        0.0,
        -0.43,
        "Open symbols denote machine-provisional anchors, not Gold.",
        transform=ax_diag.transAxes,
        fontsize=6.2,
        color=COLORS["mid"],
    )

    disagreement = tables["table3_pairwise_disagreement"]
    dis_y = np.arange(len(disagreement))[::-1]
    for y, row in zip(dis_y, disagreement):
        value = row["disagreement_rate"]
        ax_dis.plot(
            value,
            y,
            marker="o",
            markersize=6.5,
            color="#4F5963",
            markerfacecolor="white",
            markeredgewidth=1.2,
        )
        ax_dis.hlines(
            y,
            0,
            value,
            color="#B8BEC4",
            linewidth=1.2,
            zorder=0,
        )
        ax_dis.text(
            min(value + 0.035, 1.03),
            y,
            f"{row['disagreements']}/{row['both_answered']}",
            va="center",
            ha="left",
            fontsize=6.5,
        )
    ax_dis.set_yticks(dis_y)
    ax_dis.set_yticklabels(
        ["Agent vs Direct LLM", "Agent vs rules", "Direct LLM vs rules"]
    )
    ax_dis.set_xlim(0, 1.08)
    ax_dis.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax_dis.set_xticklabels(["0", "25", "50", "75", "100"])
    ax_dis.set_xlabel("Disagreement among jointly answered tasks (%)")
    ax_dis.grid(axis="x", color="#E1E5E8", linewidth=0.7)
    ax_dis.set_axisbelow(True)
    ax_dis.set_title(
        "Pairwise output disagreement",
        loc="left",
        fontsize=8.5,
        fontweight="bold",
    )
    save_figure(fig, "Figure_3_decision_diagnostics")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    tables = build_tables()
    plot_figure_1(tables)
    plot_figure_2(tables)
    plot_figure_3(tables)
    print(json.dumps({
        "output": str(OUTPUT),
        "source_data_files": len(list(SOURCE.glob("*.csv"))),
        "figure_files": len(list(FIGURES.glob("*"))),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
