from __future__ import annotations
from pathlib import Path
from typing import Mapping

from .factor_store import load_factor_dict
from .schema import ProcessCase, LCAResult

DEFAULT_FACTORS = {
    "electricity_kgco2e_per_kwh": 0.55,
    "transport_kgco2e_per_tkm": 0.09,
    "additive_kgco2e_per_kg": 0.80,
    "waste_disposal_kgco2e_per_kg": 0.02,
}


def resolve_factors(
    factors: Mapping[str, float] | str | Path | None = None,
) -> dict[str, float]:
    if factors is None:
        return dict(DEFAULT_FACTORS)
    if isinstance(factors, (str, Path)):
        return {**DEFAULT_FACTORS, **load_factor_dict(factors)}
    return {**DEFAULT_FACTORS, **dict(factors)}


def run_screening_lca(
    case: ProcessCase,
    factors: Mapping[str, float] | str | Path | None = None,
) -> LCAResult:
    factors = resolve_factors(factors)
    elec = case.electricity_kwh * factors["electricity_kgco2e_per_kwh"]
    trans = case.transport_tkm * factors["transport_kgco2e_per_tkm"]
    add = case.additive_mass_kg * factors["additive_kgco2e_per_kg"]
    impacts = {"GWP_kgCO2e_per_functional_unit": elec + trans + add}
    parts = [
        {"process": "electricity", "impact": elec},
        {"process": "transport", "impact": trans},
        {"process": "additive", "impact": add},
    ]
    parts.sort(key=lambda x: x["impact"], reverse=True)
    return LCAResult(
        functional_unit=case.functional_unit,
        impacts=impacts,
        hotspots=parts,
        assumptions=["screening factors are software-test fixtures; replace before publication"]
    )
