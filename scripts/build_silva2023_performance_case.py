from __future__ import annotations

import csv
import json
from pathlib import Path

import fitz
import numpy as np
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
CASE_DIR = (
    ROOT
    / "data"
    / "raw"
    / "public_cases"
    / "copper_slag_performance_2023"
)
PDF = CASE_DIR / "silva2023_copper_slag_performance.pdf"
FIGURE = CASE_DIR / "figure5_compressive_strength.png"

AGES = [7, 28, 56, 84, 118]
REPLACEMENTS = [0, 10, 20, 30]
BAR_X_RANGES = [
    (114, 140),
    (141, 168),
    (169, 195),
    (196, 222),
    (248, 274),
    (275, 302),
    (303, 329),
    (330, 356),
    (382, 408),
    (409, 436),
    (437, 463),
    (464, 490),
    (515, 542),
    (543, 570),
    (571, 597),
    (598, 624),
    (648, 676),
    (677, 704),
    (705, 731),
    (732, 758),
]
MIX_PROPORTIONS = {
    0: {
        "cement_kg_m3": 360.0,
        "copper_slag_kg_m3": 0.0,
        "water_kg_m3": 180.0,
        "fine_aggregate_kg_m3": 874.0,
        "coarse_aggregate_kg_m3": 964.0,
        "superplasticizer_kg_m3": 1.2,
    },
    10: {
        "cement_kg_m3": 324.0,
        "copper_slag_kg_m3": 41.27,
        "water_kg_m3": 180.0,
        "fine_aggregate_kg_m3": 874.0,
        "coarse_aggregate_kg_m3": 964.0,
        "superplasticizer_kg_m3": 1.2,
    },
    20: {
        "cement_kg_m3": 288.0,
        "copper_slag_kg_m3": 82.54,
        "water_kg_m3": 180.0,
        "fine_aggregate_kg_m3": 874.0,
        "coarse_aggregate_kg_m3": 964.0,
        "superplasticizer_kg_m3": 1.2,
    },
    30: {
        "cement_kg_m3": 252.0,
        "copper_slag_kg_m3": 123.81,
        "water_kg_m3": 180.0,
        "fine_aggregate_kg_m3": 874.0,
        "coarse_aggregate_kg_m3": 964.0,
        "superplasticizer_kg_m3": 1.2,
    },
}
TABLE4 = {
    0: {
        "water_absorption_28d_pct": 9.12,
        "apparent_density_28d_kg_m3": 2676.0,
        "permeable_voids_28d_pct": 19.59,
    },
    10: {
        "water_absorption_28d_pct": 8.39,
        "apparent_density_28d_kg_m3": 2756.0,
        "permeable_voids_28d_pct": 18.85,
    },
    20: {
        "water_absorption_28d_pct": 9.51,
        "apparent_density_28d_kg_m3": 2785.0,
        "permeable_voids_28d_pct": 20.97,
    },
    30: {
        "water_absorption_28d_pct": 10.76,
        "apparent_density_28d_kg_m3": 2852.0,
        "permeable_voids_28d_pct": 23.70,
    },
}


def extract_figure() -> None:
    document = fitz.open(PDF)
    page = document[6]
    images = page.get_images(full=True)
    if len(images) != 1:
        raise RuntimeError(
            f"Expected one image on source page 7, found {len(images)}"
        )
    extracted = document.extract_image(images[0][0])
    FIGURE.write_bytes(extracted["image"])
    document.close()


def bar_top_y(
    grayscale: np.ndarray, x_start: int, x_end: int
) -> int:
    width = x_end - x_start
    threshold = int(width * 0.65)
    for y in range(150, 560):
        dark_count = int(
            np.sum(grayscale[y, x_start:x_end] < 100)
        )
        if dark_count >= threshold:
            return y
    raise RuntimeError(
        f"Could not locate bar top for x={x_start}:{x_end}"
    )


def digitize_strengths() -> tuple[list[dict], dict]:
    image = np.array(Image.open(FIGURE).convert("L"))
    y_zero = 567.0
    y_40_mpa = 30.0
    pixels_per_mpa = (y_zero - y_40_mpa) / 40.0
    rows = []
    for index, (x_start, x_end) in enumerate(BAR_X_RANGES):
        age = AGES[index // len(REPLACEMENTS)]
        replacement = REPLACEMENTS[index % len(REPLACEMENTS)]
        y_top = bar_top_y(image, x_start, x_end)
        strength = round((y_zero - y_top) / pixels_per_mpa, 2)
        rows.append(
            {
                "age_days": age,
                "replacement_volume_pct": replacement,
                "bar_x_start": x_start,
                "bar_x_end": x_end,
                "bar_top_y": y_top,
                "compressive_strength_mpa": strength,
            }
        )
    lookup = {
        (row["age_days"], row["replacement_volume_pct"]): row[
            "compressive_strength_mpa"
        ]
        for row in rows
    }
    checks = {
        "28d_reference_vs_reported": abs(lookup[(28, 0)] - 28.12),
        "28d_30pct_vs_reported": abs(lookup[(28, 30)] - 17.17),
        "118d_reference_vs_reported": abs(lookup[(118, 0)] - 30.10),
        "118d_30pct_vs_reported": abs(lookup[(118, 30)] - 23.65),
    }
    if max(checks.values()) > 0.15:
        raise RuntimeError(
            "Digitization calibration exceeded 0.15 MPa: "
            f"{checks}"
        )
    metadata = {
        "source_pdf": str(PDF),
        "source_page": 7,
        "source_figure": 5,
        "figure_image": str(FIGURE),
        "image_width_px": int(image.shape[1]),
        "image_height_px": int(image.shape[0]),
        "axis_y_zero_px": y_zero,
        "axis_y_40_mpa_px": y_40_mpa,
        "pixels_per_mpa": pixels_per_mpa,
        "estimated_digitization_uncertainty_mpa": 0.15,
        "calibration_checks_absolute_error_mpa": checks,
        "note": (
            "Bar heights were digitized from the publisher PDF image. "
            "Table values remain exact transcriptions; strength values are "
            "derived observations with the stated uncertainty."
        ),
    }
    return rows, metadata


def main() -> None:
    CASE_DIR.mkdir(parents=True, exist_ok=True)
    extract_figure()
    digitized, metadata = digitize_strengths()
    digitized_csv = CASE_DIR / "figure5_strength_digitized.csv"
    with digitized_csv.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream, fieldnames=list(digitized[0].keys())
        )
        writer.writeheader()
        writer.writerows(digitized)
    (CASE_DIR / "figure5_digitization_metadata.json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    strengths = {
        (row["age_days"], row["replacement_volume_pct"]): row[
            "compressive_strength_mpa"
        ]
        for row in digitized
    }
    cases = []
    for replacement in REPLACEMENTS:
        row = {
            "mix_id": (
                "SILVA2023_REF"
                if replacement == 0
                else f"SILVA2023_CS{replacement}"
            ),
            "replacement_volume_pct": replacement,
            "replacement_basis": "volume",
            **MIX_PROPORTIONS[replacement],
            **TABLE4[replacement],
            "strength_digitization_uncertainty_mpa": 0.15,
            "source_id": "silva2023_copper_slag_performance",
        }
        for age in AGES:
            row[f"compressive_strength_{age}d_mpa"] = strengths[
                (age, replacement)
            ]
        cases.append(row)
    (CASE_DIR / "gold.json").write_text(
        json.dumps(cases, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    source_lines = [
        (
            "Source: Silva et al. (2023), Materials 16, 6677. "
            "DOI: 10.3390/ma16206677."
        ),
        (
            "Method: Portland cement was replaced by copper slag at 0%, "
            "10%, 20% and 30% by volume. Copper slag was crushed and "
            "milled before use."
        ),
        "",
        (
            "Table 3 columns: replacement_volume_pct, cement_kg_m3, "
            "copper_slag_kg_m3, water_kg_m3, fine_aggregate_kg_m3, "
            "coarse_aggregate_kg_m3, superplasticizer_kg_m3."
        ),
    ]
    for case in cases:
        source_lines.append(
            ", ".join(
                str(case[key])
                for key in [
                    "replacement_volume_pct",
                    "cement_kg_m3",
                    "copper_slag_kg_m3",
                    "water_kg_m3",
                    "fine_aggregate_kg_m3",
                    "coarse_aggregate_kg_m3",
                    "superplasticizer_kg_m3",
                ]
            )
        )
    source_lines.extend(
        [
            "",
            (
                "Derived Figure 5 columns: replacement_volume_pct, "
                "compressive_strength_28d_mpa, "
                "compressive_strength_118d_mpa. Values were digitized "
                "from the publisher figure with +/-0.15 MPa uncertainty."
            ),
        ]
    )
    for case in cases:
        source_lines.append(
            ", ".join(
                str(case[key])
                for key in [
                    "replacement_volume_pct",
                    "compressive_strength_28d_mpa",
                    "compressive_strength_118d_mpa",
                ]
            )
        )
    source_lines.extend(
        [
            "",
            (
                "Table 4 columns: replacement_volume_pct, "
                "water_absorption_28d_pct, "
                "apparent_density_28d_kg_m3, "
                "permeable_voids_28d_pct."
            ),
        ]
    )
    for case in cases:
        source_lines.append(
            ", ".join(
                str(case[key])
                for key in [
                    "replacement_volume_pct",
                    "water_absorption_28d_pct",
                    "apparent_density_28d_kg_m3",
                    "permeable_voids_28d_pct",
                ]
            )
        )
    (CASE_DIR / "case_text.txt").write_text(
        "\n".join(source_lines) + "\n", encoding="utf-8"
    )
    readme = """# Silva et al. 2023 copper-slag performance case

Source: Silva et al. (2023), *Exploring the Potential of Sustainable Concrete
Mixtures: Effect of Copper Slag on Mechanical Properties and Carbonation
Resistance*, Materials 16, 6677. DOI: 10.3390/ma16206677.

- Table 3 supplies exact mix proportions for 0, 10, 20 and 30 vol% copper
  slag replacement of Portland cement.
- Figure 5 supplies water-cured compressive strength at 7, 28, 56, 84 and
  118 days. Values in `figure5_strength_digitized.csv` are reproducibly
  digitized from the publisher PDF image and carry an estimated +/-0.15 MPa
  uncertainty.
- Table 4 supplies exact 28-day water absorption, apparent density and
  permeable void values.
- The copper slag was crushed and milled to an average particle size of
  24.94 micrometres; the paper does not report the corresponding industrial
  processing electricity or transport distance.

The source files are used for research verification. Publisher terms apply.
"""
    (CASE_DIR / "README.md").write_text(readme, encoding="utf-8")
    print(
        json.dumps(
            {
                "cases": len(cases),
                "digitized_strength_points": len(digitized),
                "calibration_checks": metadata[
                    "calibration_checks_absolute_error_mpa"
                ],
                "gold": str(CASE_DIR / "gold.json"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
