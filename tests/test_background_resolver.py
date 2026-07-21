from __future__ import annotations

import sqlite3
from pathlib import Path

from solid_waste_lci_agent.background_resolver import (
    BackgroundFactorResolver,
    BackgroundQuery,
    create_schema,
    normalize_name,
    normalize_unit,
)


def make_index(path: Path) -> None:
    connection = sqlite3.connect(path)
    create_schema(connection)
    activities = [
        (
            1,
            "cement-row",
            "market for cement, Portland",
            "RoW",
            "cement, Portland",
            "kg",
            1.0,
            normalize_name("market for cement, Portland"),
            normalize_name("cement, Portland"),
            1,
            0,
            0,
        ),
        (
            2,
            "cement-ch",
            "market for cement, Portland",
            "CH",
            "cement, Portland",
            "kg",
            1.0,
            normalize_name("market for cement, Portland"),
            normalize_name("cement, Portland"),
            1,
            0,
            0,
        ),
        (
            3,
            "waste-treatment",
            "treatment of waste concrete, recycling",
            "RoW",
            "waste concrete",
            "kg",
            -1.0,
            normalize_name("treatment of waste concrete, recycling"),
            normalize_name("waste concrete"),
            0,
            1,
            1,
        ),
        (
            4,
            "electricity-coal",
            "electricity production, coal",
            "CN",
            "electricity, high voltage",
            "kWh",
            1.0,
            normalize_name("electricity production, coal"),
            normalize_name("electricity, high voltage"),
            0,
            0,
            0,
        ),
        (
            5,
            "electricity-market",
            "market group for electricity, medium voltage",
            "CN",
            "electricity, medium voltage",
            "kWh",
            1.0,
            normalize_name(
                "market group for electricity, medium voltage"
            ),
            normalize_name("electricity, medium voltage"),
            1,
            0,
            0,
        ),
    ]
    connection.executemany(
        "INSERT INTO activities VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        activities,
    )
    for activity_id in range(1, 6):
        for impact, value in {
            "gwp100": float(activity_id),
            "adp_fossil": float(activity_id * 2),
            "htp_inf": float(activity_id * 3),
            "adp_elements": float(activity_id * 4),
        }.items():
            connection.execute(
                "INSERT INTO impacts VALUES (?,?,?,?)",
                (activity_id, impact, value, "test"),
            )
    connection.commit()
    connection.close()


def test_exact_hints_auto_select(tmp_path: Path) -> None:
    index = tmp_path / "test.sqlite"
    make_index(index)
    result = BackgroundFactorResolver(index).resolve(
        BackgroundQuery(
            name="Portland cement",
            unit="kg",
            geographies=("RoW", "GLO"),
            activity_name_hint="market for cement, Portland",
            reference_product_hint="cement, Portland",
        )
    )
    assert result.status == "auto_selected"
    assert result.selected is not None
    assert result.selected.dataset_id == "cement-row"
    assert result.selected.impacts["gwp100"] == 1.0


def test_generic_electricity_requires_review(tmp_path: Path) -> None:
    index = tmp_path / "test.sqlite"
    make_index(index)
    result = BackgroundFactorResolver(index).resolve(
        BackgroundQuery(
            name="electricity",
            unit="kWh",
            geographies=("CN", "RoW", "GLO"),
        )
    )
    assert result.status == "needs_review"
    assert result.selected is None


def test_contextual_electricity_selects_market(tmp_path: Path) -> None:
    index = tmp_path / "test.sqlite"
    make_index(index)
    result = BackgroundFactorResolver(index).resolve(
        BackgroundQuery(
            name="electricity, medium voltage",
            unit="kWh",
            geographies=("CN", "RoW", "GLO"),
            activity_name_hint=(
                "market group for electricity, medium voltage"
            ),
            reference_product_hint="electricity, medium voltage",
        )
    )
    assert result.status == "auto_selected"
    assert result.selected is not None
    assert result.selected.dataset_id == "electricity-market"


def test_product_query_does_not_select_negative_waste(tmp_path: Path) -> None:
    index = tmp_path / "test.sqlite"
    make_index(index)
    product = BackgroundFactorResolver(index).resolve(
        BackgroundQuery(
            name="waste concrete",
            unit="kg",
            geographies=("RoW",),
            role="product",
        )
    )
    assert product.status != "auto_selected"
    treatment = BackgroundFactorResolver(index).resolve(
        BackgroundQuery(
            name="waste concrete",
            unit="kg",
            geographies=("RoW",),
            role="treatment",
            activity_name_hint=(
                "treatment of waste concrete, recycling"
            ),
            reference_product_hint="waste concrete",
        )
    )
    assert treatment.status == "auto_selected"


def test_unit_normalization() -> None:
    assert normalize_unit("metric ton*km") == "tkm"
    assert normalize_unit("kWh") == "kwh"
