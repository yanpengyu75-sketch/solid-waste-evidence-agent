from __future__ import annotations

import hashlib
from pathlib import Path

from openpyxl import Workbook

from solid_waste_lci_agent.reported_reconstruction import (
    ReconstructionSpec,
    reconstruct_reported_outcome,
)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _spec(path: Path, **overrides: object) -> ReconstructionSpec:
    payload = {
        "reconstruction_id": "recon_1",
        "claim_id": "claim_1",
        "operation": "curve_from_xy",
        "source_path": path.name,
        "source_sha256": _sha(path),
        "source_type": "publisher_dataset",
        "value_column": None,
        "x_column": "power",
        "y_column": "yield",
        "item_column": None,
        "score_column": None,
        "direction": None,
        "parameter_name": None,
        "parameter_unit": None,
        "unit_or_type": "power (W) versus yield (wt%)",
        "basis": "reported experiment",
        "source_locator": "publisher source data",
    }
    payload.update(overrides)
    return ReconstructionSpec.model_validate(payload)


def test_curve_is_reconstructed_from_hash_verified_source(
    tmp_path: Path,
) -> None:
    source = tmp_path / "curve.csv"
    source.write_text(
        "power,yield\n400,26.0\n240,29.9\n320,31.4\n",
        encoding="utf-8",
    )
    result = reconstruct_reported_outcome(
        _spec(source),
        root=tmp_path,
    )
    assert result.status == "completed"
    assert result.source_hash_verified is True
    assert result.reconstructed_outcome is not None
    assert result.reconstructed_outcome.kind == "curve"
    assert result.reconstructed_outcome.values == [
        {"x": 240.0, "y": 29.9},
        {"x": 320.0, "y": 31.4},
        {"x": 400.0, "y": 26.0},
    ]


def test_optimum_is_derived_not_copied_from_answer(
    tmp_path: Path,
) -> None:
    source = tmp_path / "curve.csv"
    source.write_text(
        "power,yield\n240,29.9\n320,31.4\n400,26.0\n",
        encoding="utf-8",
    )
    result = reconstruct_reported_outcome(
        _spec(
            source,
            operation="optimum_from_xy",
            direction="maximize",
            parameter_name="microwave power",
            parameter_unit="W",
            unit_or_type="optimized operating condition",
        ),
        root=tmp_path,
    )
    assert result.status == "completed"
    assert result.reconstructed_outcome is not None
    assert result.reconstructed_outcome.kind == "optimum"
    assert result.reconstructed_outcome.values == [
        {
            "name": "microwave power",
            "value": 320.0,
            "unit": "W",
        }
    ]


def test_ranking_is_derived_from_scores(tmp_path: Path) -> None:
    source = tmp_path / "ranking.csv"
    source.write_text(
        "route,score\nA,4.0\nB,2.0\nC,3.0\n",
        encoding="utf-8",
    )
    result = reconstruct_reported_outcome(
        _spec(
            source,
            operation="ranking_from_scores",
            x_column=None,
            y_column=None,
            item_column="route",
            score_column="score",
            direction="minimize",
            unit_or_type="route ranking",
        ),
        root=tmp_path,
    )
    assert result.status == "completed"
    assert result.reconstructed_outcome is not None
    assert result.reconstructed_outcome.values == ["B", "C", "A"]


def test_hash_mismatch_fails_closed(tmp_path: Path) -> None:
    source = tmp_path / "curve.csv"
    source.write_text("power,yield\n240,29.9\n", encoding="utf-8")
    spec = _spec(source, source_sha256="0" * 64)
    result = reconstruct_reported_outcome(spec, root=tmp_path)
    assert result.status == "failed"
    assert result.review_items == ["source_hash_mismatch"]


def test_tied_optimum_requires_review(tmp_path: Path) -> None:
    source = tmp_path / "curve.csv"
    source.write_text(
        "power,yield\n240,31.4\n320,31.4\n",
        encoding="utf-8",
    )
    result = reconstruct_reported_outcome(
        _spec(
            source,
            operation="optimum_from_xy",
            direction="maximize",
            parameter_name="microwave power",
            parameter_unit="W",
            unit_or_type="optimized operating condition",
        ),
        root=tmp_path,
    )
    assert result.status == "needs_review"
    assert result.reconstructed_outcome is None
    assert result.review_items == ["optimum_is_tied"]


def test_curve_can_be_reconstructed_directly_from_xlsx_sheet(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.xlsx"
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Fig. 5d"
    sheet.append(["capacity", "MSP"])
    sheet.append([5, 1.67948])
    sheet.append([1500, 1.10931])
    workbook.save(source)
    result = reconstruct_reported_outcome(
        _spec(
            source,
            source_type="publisher_dataset",
            sheet_name="Fig. 5d",
            x_column="capacity",
            y_column="MSP",
        ),
        root=tmp_path,
    )
    assert result.status == "completed"
    assert result.reconstructed_outcome is not None
    assert result.reconstructed_outcome.values == [
        {"x": 5.0, "y": 1.67948},
        {"x": 1500.0, "y": 1.10931},
    ]
