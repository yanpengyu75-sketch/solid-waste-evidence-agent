from __future__ import annotations
import re
from .schema import ProcessCase, ExtractedField, Evidence, WorkflowResult
from .checks import validate_case
from .lca import run_screening_lca
from .llm_client import LLMClient

SYSTEM = """You extract only information explicitly supported by the supplied text. Never invent missing values.
Return exactly these field names when present: wet_mass_kg, moisture_mass_fraction,
additive_mass_kg, electricity_kwh, transport_tkm, product_mass_kg.
For moisture_mass_fraction, preserve the source unit as %; the deterministic code will normalize it.
Return JSON: {\"fields\":[{\"name\":string,\"value\":number|string|null,\"unit\":string|null,\"basis\":string|null,\"locator\":string,\"quote\":string,\"status\":\"reported\"|\"not_reported\"|\"needs_review\"}]}"""


def heuristic_extract(text: str, source_id: str = "demo") -> list[ExtractedField]:
    fields = []
    patterns = [
        ("wet_mass_kg", r"wet mass\s*(?::|=|is)\s*([0-9.]+)\s*kg", "kg"),
        ("moisture_mass_fraction", r"moisture\s*(?::|=|is)?\s*([0-9.]+)\s*%", "%"),
        ("additive_mass_kg", r"additive\s*[:=]\s*([0-9.]+)\s*kg", "kg"),
        ("electricity_kwh", r"electricity\s*[:=]\s*([0-9.]+)\s*kWh", "kWh"),
        ("transport_tkm", r"transport\s*[:=]\s*([0-9.]+)\s*t\*km", "t*km"),
        ("product_mass_kg", r"product\s*[:=]\s*([0-9.]+)\s*kg", "kg"),
    ]
    for name, pattern, unit in patterns:
        m = re.search(pattern, text, flags=re.I)
        if m:
            val = float(m.group(1)) / 100 if unit == "%" else float(m.group(1))
            fields.append(ExtractedField(name, val, unit, "wet" if name == "wet_mass_kg" else None, [Evidence(source_id, f"char:{m.start()}-{m.end()}", m.group(0))]))
        else:
            fields.append(ExtractedField(name, None, unit, None, [], "not_reported"))
    return fields


def llm_extract(text: str, source_id: str, client: LLMClient) -> list[ExtractedField]:
    data = client.chat_json(SYSTEM, text)
    out = []
    for x in data.get("fields", []):
        name = x.get("name", "unknown")
        value = x.get("value")
        unit = x.get("unit")
        if name == "moisture_mass_fraction" and unit == "%" and isinstance(value, (int, float)):
            value = value / 100.0
        out.append(ExtractedField(name, value, unit, x.get("basis"), [Evidence(source_id, x.get("locator", "unknown"), x.get("quote", ""))], x.get("status", "reported")))
    return out


def run_workflow(case: ProcessCase, method: str = "agent", text: str | None = None, client: LLMClient | None = None) -> WorkflowResult:
    audit = [{"event": "start", "method": method, "case_id": case.case_id}]
    if text is None:
        text = ""
    if method == "direct_llm":
        if not client or not client.available:
            raise RuntimeError("direct_llm requires an available LLMClient")
        extracted = llm_extract(text, case.source_id, client)
        audit.append({"event": "llm_extract", "mode": "direct"})
    elif method in {"schema_only", "agent"}:
        if client and client.available:
            extracted = llm_extract(text, case.source_id, client)
            audit.append({"event": "llm_extract", "mode": method})
        else:
            extracted = heuristic_extract(text, case.source_id)
            audit.append({"event": "fallback", "reason": "no API key in current process"})
    else:
        extracted = heuristic_extract(text, case.source_id)
        audit.append({"event": "manual_fixture", "mode": method})
    validation = validate_case(case)
    lca = run_screening_lca(case) if validation.passed else None
    audit.append({"event": "validate", "passed": validation.passed, "issues": validation.issues})
    return WorkflowResult(method, case.case_id, extracted, validation, lca, audit)
