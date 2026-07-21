from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterable

from .background_resolver import (
    BackgroundFactorResolver,
    BackgroundQuery,
    Resolution,
)


IMPACT_KEYS = ("gwp100", "adp_fossil", "htp_inf", "adp_elements")


@dataclass(frozen=True)
class FactorSpec:
    factor_key: str
    query: BackgroundQuery
    required: bool = True
    notes: str = ""


@dataclass(frozen=True)
class ResolvedFactorBundle:
    profile: str
    status: str
    factors_by_impact: dict[str, dict[str, float]]
    resolutions: tuple[Resolution, ...]
    metadata: dict[str, object]
    unresolved_factor_keys: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {
            "profile": self.profile,
            "status": self.status,
            "factors_by_impact": self.factors_by_impact,
            "resolutions": [
                resolution.to_dict()
                for resolution in self.resolutions
            ],
            "metadata": self.metadata,
            "unresolved_factor_keys": list(
                self.unresolved_factor_keys
            ),
        }


def _product(
    factor_key: str,
    *,
    name: str,
    activity: str,
    product: str,
    geography: str,
    unit: str,
    notes: str = "",
) -> FactorSpec:
    return FactorSpec(
        factor_key=factor_key,
        query=BackgroundQuery(
            name=name,
            unit=unit,
            geographies=(geography,),
            role="product",
            activity_name_hint=activity,
            reference_product_hint=product,
        ),
        notes=notes,
    )


COMMON_SPECS = {
    "electricity_kgco2e_per_kwh": _product(
        "electricity_kgco2e_per_kwh",
        name="electricity, medium voltage",
        activity="market group for electricity, medium voltage",
        product="electricity, medium voltage",
        geography="CN",
        unit="kWh",
    ),
    "transport_kgco2e_per_tkm": _product(
        "transport_kgco2e_per_tkm",
        name="transport, freight, lorry, unspecified",
        activity="market for transport, freight, lorry, unspecified",
        product="transport, freight, lorry, unspecified",
        geography="RoW",
        unit="tkm",
    ),
    "water_kgco2e_per_kg": _product(
        "water_kgco2e_per_kg",
        name="tap water",
        activity="market for tap water",
        product="tap water",
        geography="RoW",
        unit="kg",
    ),
    "portland_cement_kgco2e_per_kg": _product(
        "portland_cement_kgco2e_per_kg",
        name="cement, Portland",
        activity="market for cement, Portland",
        product="cement, Portland",
        geography="RoW",
        unit="kg",
    ),
    "sodium_hydroxide_kgco2e_per_kg": _product(
        "sodium_hydroxide_kgco2e_per_kg",
        name=(
            "sodium hydroxide, without water, "
            "in 50% solution state"
        ),
        activity=(
            "market for sodium hydroxide, without water, "
            "in 50% solution state"
        ),
        product=(
            "sodium hydroxide, without water, "
            "in 50% solution state"
        ),
        geography="RoW",
        unit="kg",
    ),
    "sodium_silicate_kgco2e_per_kg": _product(
        "sodium_silicate_kgco2e_per_kg",
        name=(
            "sodium silicate, without water, "
            "in 37% solution state"
        ),
        activity=(
            "market for sodium silicate, without water, "
            "in 37% solution state"
        ),
        product=(
            "sodium silicate, without water, "
            "in 37% solution state"
        ),
        geography="RoW",
        unit="kg",
    ),
}


MATERIAL_SUBSTITUTION_SPECS = (
    COMMON_SPECS["electricity_kgco2e_per_kwh"],
    COMMON_SPECS["transport_kgco2e_per_tkm"],
    COMMON_SPECS["water_kgco2e_per_kg"],
    COMMON_SPECS["portland_cement_kgco2e_per_kg"],
    _product(
        "coarse_aggregate_kgco2e_per_kg",
        name="gravel, crushed",
        activity="market for gravel, crushed",
        product="gravel, crushed",
        geography="RoW",
        unit="kg",
    ),
    _product(
        "fine_aggregate_kgco2e_per_kg",
        name="sand",
        activity="market for sand",
        product="sand",
        geography="RoW",
        unit="kg",
    ),
    _product(
        "superplasticizer_kgco2e_per_kg",
        name=(
            "plasticiser, for concrete, based on "
            "sulfonated melamine formaldehyde"
        ),
        activity=(
            "market for plasticiser, for concrete, based on "
            "sulfonated melamine formaldehyde"
        ),
        product=(
            "plasticiser, for concrete, based on "
            "sulfonated melamine formaldehyde"
        ),
        geography="GLO",
        unit="kg",
    ),
    _product(
        "copper_cathode_kgco2e_per_kg",
        name="copper, cathode",
        activity="market for copper, cathode",
        product="copper, cathode",
        geography="GLO",
        unit="kg",
        notes="Scenario-only allocation factor.",
    ),
    FactorSpec(
        factor_key="copper_slag_market_kgco2e_per_kg",
        query=BackgroundQuery(
            name="copper slag",
            unit="kg",
            geographies=("GLO",),
            role="waste",
            activity_name_hint="market for copper slag",
            reference_product_hint="copper slag",
        ),
        notes=(
            "Negative-reference waste-flow dataset; only used when "
            "an explicit treatment-service scenario is enabled."
        ),
    ),
)


SEPARATION_MEMBRANE_SPECS = (
    FactorSpec(
        factor_key="electricity_cn_medium_voltage",
        query=COMMON_SPECS[
            "electricity_kgco2e_per_kwh"
        ].query,
    ),
    _product(
        "bauxite_market",
        name="bauxite",
        activity="market for bauxite",
        product="bauxite",
        geography="GLO",
        unit="kg",
    ),
    _product(
        "aluminium_oxide_non_metallurgical",
        name="aluminium oxide, non-metallurgical",
        activity="market for aluminium oxide, non-metallurgical",
        product="aluminium oxide, non-metallurgical",
        geography="RoW",
        unit="kg",
    ),
    _product(
        "maize_starch_market",
        name="maize starch",
        activity="market for maize starch",
        product="maize starch",
        geography="GLO",
        unit="kg",
    ),
)


ALKALI_ACTIVATED_BINDER_SPECS = (
    COMMON_SPECS["electricity_kgco2e_per_kwh"],
    COMMON_SPECS["transport_kgco2e_per_tkm"],
    COMMON_SPECS["water_kgco2e_per_kg"],
    COMMON_SPECS["portland_cement_kgco2e_per_kg"],
    COMMON_SPECS["sodium_hydroxide_kgco2e_per_kg"],
    COMMON_SPECS["sodium_silicate_kgco2e_per_kg"],
)


PROFILES: dict[str, tuple[FactorSpec, ...]] = {
    "material_substitution": MATERIAL_SUBSTITUTION_SPECS,
    "separation_membrane": SEPARATION_MEMBRANE_SPECS,
    "alkali_activated_binder": ALKALI_ACTIVATED_BINDER_SPECS,
}


class BackgroundFactorService:
    def __init__(self, index_path: str | Path):
        self.resolver = BackgroundFactorResolver(index_path)

    def resolve_specs(
        self,
        profile: str,
        specs: Iterable[FactorSpec],
    ) -> ResolvedFactorBundle:
        specs = tuple(specs)
        resolutions = tuple(
            self.resolver.resolve(spec.query)
            for spec in specs
        )
        unresolved = tuple(
            spec.factor_key
            for spec, resolution in zip(specs, resolutions)
            if spec.required
            and (
                resolution.status != "auto_selected"
                or resolution.selected is None
            )
        )
        factors: dict[str, dict[str, float]] = {
            impact_key: {} for impact_key in IMPACT_KEYS
        }
        if not unresolved:
            for spec, resolution in zip(specs, resolutions):
                selected = resolution.selected
                if selected is None:
                    continue
                for impact_key in IMPACT_KEYS:
                    if impact_key in selected.impacts:
                        factors[impact_key][spec.factor_key] = (
                            selected.impacts[impact_key]
                        )
        return ResolvedFactorBundle(
            profile=profile,
            status="resolved" if not unresolved else "needs_review",
            factors_by_impact=factors,
            resolutions=resolutions,
            metadata=self.resolver.metadata(),
            unresolved_factor_keys=unresolved,
        )

    def resolve_profile(self, profile: str) -> ResolvedFactorBundle:
        try:
            specs = PROFILES[profile]
        except KeyError as exc:
            raise KeyError(
                f"Unknown background-factor profile: {profile}"
            ) from exc
        return self.resolve_specs(profile, specs)


def compact_background_audit(
    bundle: ResolvedFactorBundle,
) -> dict[str, object]:
    selections = []
    for resolution in bundle.resolutions:
        selected = resolution.selected
        selections.append(
            {
                "query": asdict(resolution.query),
                "status": resolution.status,
                "dataset_id": (
                    selected.dataset_id if selected else None
                ),
                "activity_name": (
                    selected.activity_name if selected else None
                ),
                "reference_product": (
                    selected.reference_product if selected else None
                ),
                "geography": (
                    selected.geography if selected else None
                ),
                "unit": selected.unit if selected else None,
                "reference_amount": (
                    selected.reference_amount if selected else None
                ),
                "score": selected.score if selected else None,
                "candidate_count": len(resolution.candidates),
            }
        )
    source_file = bundle.metadata.get("source_file")
    return {
        "profile": bundle.profile,
        "status": bundle.status,
        "unresolved_factor_keys": list(
            bundle.unresolved_factor_keys
        ),
        "source_file_name": (
            Path(str(source_file)).name if source_file else None
        ),
        "license_note": bundle.metadata.get("license_note"),
        "selections": selections,
    }
