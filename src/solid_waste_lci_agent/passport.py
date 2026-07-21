from __future__ import annotations

from .schema import WasteValorizationPassport


MASS_FIELDS = {
    "cement_kg_m3",
    "copper_slag_kg_m3",
    "water_kg_m3",
    "fine_aggregate_kg_m3",
    "coarse_aggregate_kg_m3",
    "superplasticizer_kg_m3",
}


def validate_passport(
    passport: WasteValorizationPassport,
) -> list[str]:
    issues: list[str] = []
    if passport.replacement_basis not in {"mass", "volume"}:
        issues.append(
            "replacement_basis must be explicitly 'mass' or 'volume'"
        )
    if not passport.functional_unit.strip():
        issues.append("functional_unit is required")
    if not passport.foreground_cases:
        issues.append("at least one foreground case is required")
    for index, case in enumerate(passport.foreground_cases):
        for field in MASS_FIELDS.intersection(case):
            try:
                value = float(case[field])
            except (TypeError, ValueError):
                issues.append(
                    f"foreground_cases[{index}].{field} is not numeric"
                )
                continue
            if value < 0:
                issues.append(
                    f"foreground_cases[{index}].{field} is negative"
                )
    allocation_mode = passport.allocation.get("mode")
    if allocation_mode in {"economic", "mass", "energy"}:
        fraction = passport.allocation.get("fraction")
        if fraction is None:
            issues.append(
                "allocation fraction is required for allocated scenarios"
            )
        elif not 0 <= float(fraction) <= 1:
            issues.append("allocation fraction must be between 0 and 1")
    return issues


def assert_valid_passport(
    passport: WasteValorizationPassport,
) -> None:
    issues = validate_passport(passport)
    if issues:
        raise ValueError("; ".join(issues))
