from __future__ import annotations
from typing import Iterable
from .schema import ExtractedField, WorkflowResult

def field_accuracy(pred: Iterable[ExtractedField], gold: dict[str, float], tolerance: float = 1e-6) -> dict:
    p = {x.name: x for x in pred}
    matched = 0; reported = 0; errors = []
    for name, value in gold.items():
        x = p.get(name)
        if x and x.value is not None:
            reported += 1
            try:
                err = abs(float(x.value) - value) / max(abs(value), tolerance)
                errors.append(err)
                if err <= 0.05: matched += 1
            except (TypeError, ValueError):
                errors.append(float("inf"))
    return {"field_count": len(gold), "reported": reported, "within_5pct": matched, "coverage": reported / max(len(gold),1), "accuracy_within_5pct": matched / max(len(gold),1), "numeric_relative_errors": errors}

def downstream_summary(results: Iterable[WorkflowResult]) -> list[dict]:
    rows=[]
    for r in results:
        rows.append({"method":r.method, "case_id":r.case_id, "physical_pass":r.validation.passed, "mass_error":r.validation.mass_closure_error, "gwp": None if not r.lca else r.lca.impacts.get("GWP_kgCO2e_per_functional_unit")})
    return rows
