from __future__ import annotations

from pathlib import Path

from .plugins import (
    AlkaliActivatedBinderPlugin,
    MaterialSubstitutionPlugin,
    SeparationMembranePlugin,
    UnitOperationGraphPlugin,
)
from .plugins.base import ProcessPlugin


KEYWORDS = {
    "material_substitution": {
        "concrete": 3,
        "cement": 3,
        "compressive strength": 2,
        "aggregate": 2,
        "replacement": 1,
        "slag": 1,
    },
    "separation_membrane": {
        "membrane": 4,
        "flux": 3,
        "transmembrane": 3,
        "rejection": 2,
        "sinter": 2,
        "filtration": 2,
    },
    "alkali_activated_binder": {
        "alkali-activated": 5,
        "alkali activated": 5,
        "geopolymer": 4,
        "alkaline activator": 4,
        "sodium silicate": 3,
        "sodium hydroxide": 3,
        "precursor": 2,
        "fly ash": 1,
        "steel slag": 1,
    },
    "unit_operation_graph": {
        "collection": 1,
        "transport": 1,
        "sorting": 2,
        "washing": 2,
        "grinding": 2,
        "milling": 2,
        "mixing": 1,
        "separation": 2,
        "filtration": 2,
        "drying": 2,
        "thermal treatment": 3,
        "calcination": 3,
        "pyrolysis": 3,
        "leaching": 3,
        "extraction": 2,
        "precipitation": 2,
        "recovery": 2,
        "recycling": 2,
        "conversion": 2,
    },
}

WASTE_TERMS = {
    "waste",
    "residue",
    "sludge",
    "slag",
    "ash",
    "tailings",
    "spent",
    "discarded",
    "by-product",
    "recycling",
}

PROCESS_TERMS = {
    "pyrolysis",
    "gasification",
    "calcination",
    "leaching",
    "extraction",
    "recovery",
    "washing",
    "sorting",
    "separation",
    "filtration",
    "drying",
    "hydrothermal",
    "fermentation",
    "conversion",
    "valorization",
    "upcycling",
    "recycling",
    "thermal treatment",
}


def _contains_any(text: str, terms: set[str]) -> bool:
    return any(term in text for term in terms)


def _specific_compatibility(text: str) -> dict[str, bool]:
    """Require a plugin's actual data contract, not incidental keywords."""
    material_substitution = (
        _contains_any(text, {"concrete", "cement"})
        and _contains_any(
            text,
            {
                "replacement",
                "replaced",
                "substitution",
                "substituted",
            },
        )
        and _contains_any(
            text,
            {
                "compressive strength",
                "compressive_strength",
            },
        )
        and _contains_any(
            text,
            {
                "mix proportion",
                "mixture proportion",
                "kg/m3",
                "kg m−3",
                "kg m-3",
                "_kg_m3",
            },
        )
    )
    separation_membrane = (
        "membrane" in text
        and _contains_any(
            text,
            {
                "water flux",
                "permeate flux",
                "flux recovery",
                "frr",
                "transmembrane pressure",
                "oil rejection",
                " j0",
                "j0,",
            },
        )
        and _contains_any(
            text,
            {
                "sinter",
                "firing",
                "starch",
                "membrane formulation",
                "support areal mass",
                "sample_code",
            },
        )
    )
    alkali_activated_binder = (
        _contains_any(
            text,
            {
                "alkali-activated",
                "alkali activated",
                "geopolymer",
            },
        )
        and _contains_any(
            text,
            {
                "binder",
                "mortar",
                "paste",
                "concrete",
                "precursor",
            },
        )
        and _contains_any(
            text,
            {
                "sodium silicate",
                "sodium hydroxide",
                "alkaline activator",
                "alkali activator",
            },
        )
    )
    return {
        "material_substitution": material_substitution,
        "separation_membrane": separation_membrane,
        "alkali_activated_binder": alkali_activated_binder,
    }


def classify_archetype(text: str) -> tuple[str, dict[str, int]]:
    """Select a specialized compiler only on positive compatibility evidence.

    The reusable unit-operation graph is the default for a recognizable
    waste-processing paper. Specialized plugins are optional accelerators
    whose narrower field contracts must be supported by the source text.
    """
    normalized = text.casefold()
    scores = {
        archetype: sum(
            weight
            for keyword, weight in keywords.items()
            if keyword in normalized
        )
        for archetype, keywords in KEYWORDS.items()
        if archetype != "unit_operation_graph"
    }
    generic_score = sum(
        term in normalized for term in WASTE_TERMS
    ) + sum(term in normalized for term in PROCESS_TERMS)
    scores["unit_operation_graph"] = generic_score

    compatible = [
        archetype
        for archetype, supported in _specific_compatibility(
            normalized
        ).items()
        if supported
    ]
    if len(compatible) == 1:
        return compatible[0], scores

    generic_eligible = (
        _contains_any(normalized, WASTE_TERMS)
        and _contains_any(normalized, PROCESS_TERMS)
    )
    if generic_eligible:
        return "unit_operation_graph", scores
    return "unsupported", scores


def plugin_registry(project_root: Path) -> dict[str, ProcessPlugin]:
    return {
        "material_substitution": MaterialSubstitutionPlugin(project_root),
        "separation_membrane": SeparationMembranePlugin(project_root),
        "alkali_activated_binder": AlkaliActivatedBinderPlugin(
            project_root
        ),
        "unit_operation_graph": UnitOperationGraphPlugin(project_root),
    }
