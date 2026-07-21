from __future__ import annotations

from pathlib import Path

from tests.test_claim_agent import FakeClaimClient
from solid_waste_lci_agent.claim_agent import run_claim_readiness_agent


class WrongPageClaimClient(FakeClaimClient):
    def chat_json_schema(self, system, user, schema, **kwargs):
        raw = super().chat_json_schema(system, user, schema, **kwargs)
        for claim in raw["claims"]:
            for field in (
                "claim_text",
                "material_or_waste_stream",
                "valorization_route",
                "comparator",
            ):
                if claim[field]["status"] == "reported":
                    claim[field]["evidence"]["page"] = 2
            claim["outcome_evidence"]["page"] = 2
            for condition in claim["reported_conditions"]:
                condition["evidence"]["page"] = 2
        return raw


def test_claim_agent_records_relocated_evidence_page(
    tmp_path: Path,
) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\n"
        "Pine needles were pyrolysed. "
        "Bio-oil yield was 28.98% at 500 °C.\n"
        "[PAGE 2]\nSupporting discussion only.",
        encoding="utf-8",
    )
    output = tmp_path / "run"
    result = run_claim_readiness_agent(
        source,
        output,
        client=WrongPageClaimClient(),
        max_retries=0,
    )
    assert result.evidence_verified_claim_count == 1
    assert result.review_items == []
    payload = (
        output / "claim_extraction.json"
    ).read_text(encoding="utf-8")
    assert '"page": 1' in payload
    assert "relocated from page 2 to page 1" in payload
