from __future__ import annotations

from solid_waste_lci_agent.alkali_activated_binder_lca import (
    compute_impacts,
    normalized_flows,
    processing_energy_crossover,
)
from solid_waste_lci_agent.archetypes import classify_archetype


def factors():
    return {
        impact: {
            "sodium_silicate_kgco2e_per_kg": 2.0,
            "sodium_hydroxide_kgco2e_per_kg": 1.5,
            "water_kgco2e_per_kg": 0.001,
            "electricity_kgco2e_per_kwh": 0.8,
        }
        for impact in (
            "gwp100",
            "adp_fossil",
            "htp_inf",
            "adp_elements",
        )
    }


def case(strength: float):
    return {
        "primary_waste_precursor_kg": 0.210,
        "secondary_precursor_kg": 0.090,
        "other_precursor_kg": 0.0,
        "sodium_silicate_kg": 0.01446,
        "sodium_hydroxide_kg": 0.00231,
        "water_kg": 0.03333,
        "compressive_strength_28d_mpa": strength,
    }


def test_batch_normalizes_to_one_kg_fresh_mix() -> None:
    assert abs(sum(normalized_flows(case(55.6)).values()) - 1) < 1e-12


def test_activator_and_processing_energy_are_counted() -> None:
    baseline, contributions = compute_impacts(case(55.6), factors())
    processed, _ = compute_impacts(
        case(55.6),
        factors(),
        processing_kwh_per_kg_primary_waste=0.2,
    )
    assert contributions["gwp100"]["sodium_silicate"] > 0
    assert processed["gwp100"] > baseline["gwp100"]


def test_strength_gain_creates_positive_processing_crossover() -> None:
    threshold = processing_energy_crossover(
        case(55.6), case(23.8), factors()
    )
    assert threshold is not None and threshold > 0


def test_classifier_selects_alkali_activated_binder() -> None:
    archetype, _ = classify_archetype(
        "Steel slag and fly ash were mixed with sodium silicate and "
        "sodium hydroxide as an alkaline activator to prepare an "
        "alkali-activated binder."
    )
    assert archetype == "alkali_activated_binder"
