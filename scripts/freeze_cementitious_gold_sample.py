from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFESTS = [
    (
        "unseen_v2",
        ROOT
        / (
            "data/corpus/discovery/cementitious_v2/"
            "cementitious_unseen_v2_manifest.csv"
        ),
    ),
    (
        "checkpoint_v3",
        ROOT
        / (
            "data/corpus/discovery/cementitious_v3_checkpoint/"
            "cementitious_checkpoint_v3_manifest.csv"
        ),
    ),
    (
        "checkpoint_v4",
        ROOT
        / (
            "data/corpus/discovery/cementitious_v3_checkpoint/"
            "cementitious_checkpoint_v4_manifest.csv"
        ),
    ),
]
OUTPUT_DIR = ROOT / "data/corpus/gold/cementitious_sequential_v1"
MANIFEST = OUTPUT_DIR / "gold_sample_manifest.csv"
AUDIT = OUTPUT_DIR / "gold_sample_audit.json"
SEED = "cementitious-gold-sequential-v1-20260715"
STAGE_1 = 40
STAGE_2_RESERVE = 40


def _read(path: Path) -> list[dict[str, str]]:
    return list(csv.DictReader(path.open(encoding="utf-8-sig")))


def _worst_case_half_width(
    sample_size: int,
    population: int,
    *,
    z: float = 1.96,
) -> float:
    finite_population = math.sqrt(
        (population - sample_size) / (population - 1)
    )
    return z * math.sqrt(0.25 / sample_size) * finite_population


def main() -> int:
    rows = []
    seen = {"paper_id": set(), "doi": set(), "sha256": set()}
    duplicate_counts: Counter[str] = Counter()
    for batch, path in MANIFESTS:
        for row in _read(path):
            normalized = dict(row)
            normalized["source_batch"] = batch
            for key in seen:
                value = str(normalized.get(key) or "").strip().lower()
                if value and value in seen[key]:
                    duplicate_counts[key] += 1
                if value:
                    seen[key].add(value)
            source = ROOT / normalized["source_path"]
            if not source.exists():
                raise FileNotFoundError(source)
            digest = hashlib.sha256(source.read_bytes()).hexdigest()
            if digest != normalized["sha256"]:
                raise ValueError(
                    f"source hash changed: {normalized['paper_id']}"
                )
            normalized["gold_selection_key"] = hashlib.sha256(
                (
                    f"{SEED}|{normalized['paper_id']}|"
                    f"{normalized['sha256']}"
                ).encode("utf-8")
            ).hexdigest()
            rows.append(normalized)
    if duplicate_counts:
        raise ValueError(f"duplicate frozen candidates: {duplicate_counts}")
    rows.sort(key=lambda row: row["gold_selection_key"])
    selected = rows[: STAGE_1 + STAGE_2_RESERVE]
    for rank, row in enumerate(selected, start=1):
        row.update(
            {
                "gold_rank": rank,
                "gold_stage": (
                    "G1_primary"
                    if rank <= STAGE_1
                    else "G2_reserve"
                ),
                "selection_inputs": (
                    "paper_id|sha256|fixed_seed_only"
                ),
                "agent_output_consulted_for_selection": "false",
                "annotation_status": "not_started",
                "annotator_design": "single_expert_blinded",
                "gold_use": (
                    "extraction accuracy, evidence support and "
                    "Gold-corrected downstream dataset"
                ),
                "notes": (
                    "Annotate from the PDF without opening any Agent result "
                    "folder. Waste class is metadata navigation only and "
                    "has not been human verified."
                ),
            }
        )
    columns = [
        "gold_rank",
        "gold_stage",
        "paper_id",
        "doi",
        "title",
        "journal",
        "year",
        "waste_class",
        "source_batch",
        "source_path",
        "sha256",
        "gold_selection_key",
        "selection_inputs",
        "agent_output_consulted_for_selection",
        "annotation_status",
        "annotator_design",
        "gold_use",
        "notes",
    ]
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=columns,
            extrasaction="ignore",
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(selected)
    population = len(rows)
    audit = {
        "status": "gold_sample_frozen_metadata_only",
        "population_papers": population,
        "selected_papers": len(selected),
        "g1_primary_papers": STAGE_1,
        "g2_reserve_papers": STAGE_2_RESERVE,
        "selection_seed_sha256": hashlib.sha256(
            SEED.encode("utf-8")
        ).hexdigest(),
        "selection_inputs": [
            "paper_id",
            "source_pdf_sha256",
            "fixed_seed",
        ],
        "agent_output_consulted_for_selection": False,
        "single_expert_blinded_annotation": True,
        "source_batch_counts": dict(
            sorted(Counter(row["source_batch"] for row in selected).items())
        ),
        "g1_source_batch_counts": dict(
            sorted(
                Counter(
                    row["source_batch"]
                    for row in selected
                    if row["gold_stage"] == "G1_primary"
                ).items()
            )
        ),
        "waste_class_counts": dict(
            sorted(Counter(row["waste_class"] for row in selected).items())
        ),
        "paper_level_worst_case_95ci_half_width": {
            "g1_40_with_finite_population_correction": (
                _worst_case_half_width(STAGE_1, population)
            ),
            "g1_plus_g2_80_with_finite_population_correction": (
                _worst_case_half_width(
                    STAGE_1 + STAGE_2_RESERVE,
                    population,
                )
            ),
        },
        "sequential_rule": (
            "Annotate G1 first. Release the pre-frozen G2 reserve only if "
            "the achieved confidence interval, error-stratum coverage or "
            "Gold-corrected learning stability is inadequate."
        ),
        "important_limit": (
            "The confidence-width calculation is a worst-case paper-level "
            "proportion scenario. Field-level metrics are clustered within "
            "papers and must use paper-cluster bootstrap intervals."
        ),
        "manifest": str(MANIFEST.relative_to(ROOT)),
    }
    AUDIT.write_text(
        json.dumps(audit, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(audit, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
