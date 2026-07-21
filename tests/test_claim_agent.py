from __future__ import annotations

import copy
from pathlib import Path

from solid_waste_lci_agent.claim_agent import (
    run_claim_readiness_agent,
)


class FakeClaimClient:
    available = True
    mode = "fake"
    model = "fake-claim-model"

    def chat_json_schema(self, system, user, schema, **kwargs):
        assert "Do not calculate" in system
        assert "DOCUMENT_ID: doc_" in user
        document_id = user.split("DOCUMENT_ID: ", 1)[1].splitlines()[0]
        evidence = {
            "page": 1,
            "locator": "Results",
            "table_or_figure": None,
            "quote": "Bio-oil yield was 28.98% at 500 °C.",
            "evidence_type": "text",
        }
        reported_text = {
            "value": "Bio-oil yield was 28.98% at 500 °C.",
            "status": "reported",
            "evidence": evidence,
        }
        absent_text = {
            "value": None,
            "status": "not_reported",
            "evidence": {
                "page": None,
                "locator": "",
                "table_or_figure": None,
                "quote": "",
                "evidence_type": "text",
            },
        }
        return {
            "document_id": document_id,
            "claims": [
                {
                    "claim_id": "claim_01",
                    "comparative": False,
                    "claim_text": reported_text,
                    "material_or_waste_stream": {
                        "value": "pine needles",
                        "status": "reported",
                        "evidence": {
                            **evidence,
                            "quote": "Pine needles were pyrolysed.",
                        },
                    },
                    "valorization_route": {
                        "value": "pyrolysis",
                        "status": "reported",
                        "evidence": {
                            **evidence,
                            "quote": "Pine needles were pyrolysed.",
                        },
                    },
                    "outcome_kind": "scalar",
                    "outcome_values": [28.98],
                    "curve_points": [],
                    "ranking_items": [],
                    "optimum_parameters": [],
                    "outcome_unit_or_type": "%",
                    "outcome_basis": None,
                    "outcome_evidence": evidence,
                    "conditions_status": "reported",
                    "reported_conditions": [
                        {
                            "name": "temperature",
                            "value": 500,
                            "unit": "°C",
                            "basis": None,
                            "status": "reported",
                            "evidence": evidence,
                        }
                    ],
                    "comparator": absent_text,
                    "reconstruction_reference": "reported_table",
                    "required_reconstruction_inputs_complete": True,
                    "boundary_status": "not_applicable",
                    "uncertainty_status": "not_reported",
                    "available_stressors": [],
                    "unresolved_conflicts": [],
                }
            ],
            "notes": [],
        }


def test_claim_agent_extracts_and_assigns_readiness(tmp_path: Path) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\n"
        "Pine needles were pyrolysed. "
        "Bio-oil yield was 28.98% at 500 °C.",
        encoding="utf-8",
    )
    output = tmp_path / "run"
    result = run_claim_readiness_agent(
        source,
        output,
        client=FakeClaimClient(),
        max_retries=0,
    )
    assert result.status == "completed"
    assert result.extracted_claim_count == 1
    assert result.evidence_verified_claim_count == 1
    assert result.accepted_reconstruction_count == 0
    assert result.readiness_counts == {
        "reported_but_not_reconstructible": 1
    }
    assert (output / "claim_extraction.json").exists()
    assert (output / "readiness_results.json").exists()


class NoClaimClient(FakeClaimClient):
    def chat_json_schema(self, system, user, schema, **kwargs):
        document_id = user.split("DOCUMENT_ID: ", 1)[1].splitlines()[0]
        return {
            "document_id": document_id,
            "claims": [],
            "notes": ["No reported quantitative claim found."],
        }


def test_claim_agent_abstains_when_no_claim_is_found(
    tmp_path: Path,
) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "This paper contains only qualitative discussion.",
        encoding="utf-8",
    )
    result = run_claim_readiness_agent(
        source,
        tmp_path / "run",
        client=NoClaimClient(),
        max_retries=0,
    )
    assert result.status == "abstained"
    assert result.abstention_reason == "no_quantitative_claims_found"


class SummaryFallbackClient(FakeClaimClient):
    def chat_json_schema(self, system, user, schema, **kwargs):
        raw = copy.deepcopy(
            super().chat_json_schema(
                system,
                user,
                schema,
                **kwargs,
            )
        )
        raw["claims"][0]["claim_text"]["evidence"] = copy.deepcopy(
            raw["claims"][0]["claim_text"]["evidence"]
        )
        raw["claims"][0]["claim_text"]["evidence"]["quote"] = (
            "A concise paraphrase that is not present in the source."
        )
        return raw


def test_claim_summary_can_link_to_verified_outcome_quote(
    tmp_path: Path,
) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\n"
        "Pine needles were pyrolysed. "
        "Bio-oil yield was 28.98% at 500 °C.",
        encoding="utf-8",
    )
    output = tmp_path / "run"
    result = run_claim_readiness_agent(
        source,
        output,
        client=SummaryFallbackClient(),
        max_retries=0,
    )
    assert result.evidence_verified_claim_count == 1
    assert not any(
        "claim_text: unverified quote" in item
        for item in result.review_items
    )


class QueryAwareClient(FakeClaimClient):
    def chat_json_schema(self, system, user, schema, **kwargs):
        assert "at most 8 claims" in system
        assert "never hide that objective value inside an optimum claim" in system
        assert "conversion plus selectivity" in system
        assert "two different products are not replicates" in system
        assert (
            "SCIENTIFIC_QUESTION: What conversion or product yield is "
            "reported for the waste feed?" in user
        )
        return super().chat_json_schema(
            system,
            user,
            schema,
            **kwargs,
        )


def test_claim_agent_accepts_a_process_independent_question(
    tmp_path: Path,
) -> None:
    source = tmp_path / "paper.txt"
    source.write_text(
        "[PAGE 1]\n"
        "Pine needles were pyrolysed. "
        "Bio-oil yield was 28.98% at 500 °C.",
        encoding="utf-8",
    )
    result = run_claim_readiness_agent(
        source,
        tmp_path / "run",
        client=QueryAwareClient(),
        max_retries=0,
        scientific_question=(
            "What conversion or product yield is reported for the waste feed?"
        ),
        max_claims=8,
    )
    assert result.scientific_question is not None
    assert result.max_claims == 8
