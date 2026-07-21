from __future__ import annotations

from pathlib import Path

from solid_waste_lci_agent.background_profiles import (
    BackgroundFactorService,
    FactorSpec,
)
from solid_waste_lci_agent.background_resolver import BackgroundQuery

from test_background_resolver import make_index


def test_service_compiles_resolved_profile(tmp_path: Path) -> None:
    index = tmp_path / "test.sqlite"
    make_index(index)
    service = BackgroundFactorService(index)
    bundle = service.resolve_specs(
        "fixture",
        [
            FactorSpec(
                factor_key="cement",
                query=BackgroundQuery(
                    name="cement, Portland",
                    unit="kg",
                    geographies=("RoW",),
                    activity_name_hint="market for cement, Portland",
                    reference_product_hint="cement, Portland",
                ),
            )
        ],
    )
    assert bundle.status == "resolved"
    assert bundle.unresolved_factor_keys == ()
    assert bundle.factors_by_impact["gwp100"]["cement"] == 1.0


def test_service_withholds_factors_if_required_match_is_ambiguous(
    tmp_path: Path,
) -> None:
    index = tmp_path / "test.sqlite"
    make_index(index)
    service = BackgroundFactorService(index)
    bundle = service.resolve_specs(
        "fixture",
        [
            FactorSpec(
                factor_key="electricity",
                query=BackgroundQuery(
                    name="electricity",
                    unit="kWh",
                    geographies=("CN",),
                ),
            )
        ],
    )
    assert bundle.status == "needs_review"
    assert bundle.unresolved_factor_keys == ("electricity",)
    assert bundle.factors_by_impact["gwp100"] == {}
