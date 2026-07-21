from __future__ import annotations

MASS_TO_KG = {"kg": 1.0, "g": 1e-3, "t": 1000.0, "tonne": 1000.0, "ton": 1000.0}
ENERGY_TO_KWH = {"kwh": 1.0, "mwh": 1000.0, "mj": 1.0 / 3.6}

def mass_to_kg(value: float, unit: str) -> float:
    key = unit.strip().lower()
    if key not in MASS_TO_KG:
        raise ValueError(f"Unsupported mass unit: {unit}")
    return value * MASS_TO_KG[key]

def energy_to_kwh(value: float, unit: str) -> float:
    key = unit.strip().lower()
    if key not in ENERGY_TO_KWH:
        raise ValueError(f"Unsupported energy unit: {unit}")
    return value * ENERGY_TO_KWH[key]

def wet_to_dry_mass(wet_mass_kg: float, moisture_mass_fraction: float) -> float:
    if not 0 <= moisture_mass_fraction < 1:
        raise ValueError("moisture_mass_fraction must be in [0, 1)")
    return wet_mass_kg * (1 - moisture_mass_fraction)

def dry_to_wet_mass(dry_mass_kg: float, moisture_mass_fraction: float) -> float:
    if not 0 <= moisture_mass_fraction < 1:
        raise ValueError("moisture_mass_fraction must be in [0, 1)")
    return dry_mass_kg / (1 - moisture_mass_fraction)
