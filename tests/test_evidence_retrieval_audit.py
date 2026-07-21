from __future__ import annotations

from scripts.audit_evidence_retrieval_pilot import build_audit


def test_repository_retrieval_pilot_preserves_access_boundaries() -> None:
    audit = build_audit()
    assert audit["attempted"] == 18
    assert audit["verified_pdf"] == 11
    low, high = audit["verified_fraction_wilson_95ci"]
    assert 0.38 < low < 0.40
    assert 0.79 < high < 0.81
    assert audit["retrieval_exhausted"] == 7
    assert audit["parsed_verified_pdf"] == 11
    assert audit["all_verified_files_pass_byte_size_hash_checks"] is True
    assert audit["all_verified_pdfs_parsed"] is True
    assert audit["all_items_not_read"] is True
    assert audit["retrieval_failure_is_paywall_evidence"] is False
    assert audit["formal_inclusion_completed"] is False
    assert audit["eligible_for_formal_evaluation"] is False
    assert audit["error_count"] == 0
