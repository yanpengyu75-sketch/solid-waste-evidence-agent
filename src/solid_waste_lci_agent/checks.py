from __future__ import annotations
from .schema import ProcessCase, ValidationResult
from .normalize import wet_to_dry_mass


def validate_case(case: ProcessCase, tolerance: float = 0.02) -> ValidationResult:
    issues = []
    dry_feed = wet_to_dry_mass(case.feedstock.wet_mass_kg, case.feedstock.moisture_mass_fraction)
    additive = case.additive_mass_kg
    product = case.product_mass_kg
    # Water is not carried into the dry product balance in this first archetype.
    input_dry_mass = dry_feed + additive
    mass_error = abs(input_dry_mass - product) / max(input_dry_mass, 1e-12)
    if mass_error > tolerance:
        issues.append(f"dry mass closure exceeds tolerance: {mass_error:.4f}")

    elems = sorted(set(case.feedstock.composition_mass_fraction) | set(case.product_composition_mass_fraction))
    elemental = {}
    for elem in elems:
        in_mass = dry_feed * case.feedstock.composition_mass_fraction.get(elem, 0.0)
        out_mass = product * case.product_composition_mass_fraction.get(elem, 0.0)
        elemental[elem] = abs(in_mass - out_mass) / max(abs(in_mass), 1e-12) if in_mass else abs(out_mass)
        if elemental[elem] > tolerance:
            issues.append(f"element closure exceeds tolerance for {elem}: {elemental[elem]:.4f}")

    if case.electricity_kwh < 0 or case.transport_tkm < 0:
        issues.append("negative energy or transport input")
    if not case.functional_unit:
        issues.append("missing functional unit")
    return ValidationResult(not issues, mass_error, elemental, issues)
