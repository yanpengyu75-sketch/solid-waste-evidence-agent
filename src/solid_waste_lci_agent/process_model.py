from __future__ import annotations
from .schema import ProcessCase, Flow
from .normalize import wet_to_dry_mass


def compile_foreground_flows(case: ProcessCase) -> list[Flow]:
    dry_feed = wet_to_dry_mass(case.feedstock.wet_mass_kg, case.feedstock.moisture_mass_fraction)
    return [
        Flow(case.feedstock.name, dry_feed, "kg", "input", source=case.source_id),
        Flow("additive", case.additive_mass_kg, "kg", "input", source=case.source_id),
        Flow("electricity", case.electricity_kwh, "kWh", "input", source=case.source_id),
        Flow("transport", case.transport_tkm, "t*km", "input", source=case.source_id),
        Flow("qualified product", case.product_mass_kg, "kg", "output", source=case.source_id),
    ]
