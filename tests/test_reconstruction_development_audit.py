from __future__ import annotations

from scripts.audit_reconstruction_development import build_audit


def test_real_source_data_reconstruction_is_development_only() -> None:
    audit = build_audit()
    assert audit["verified_source_data_files"] == 14
    assert audit["papers_with_verified_source_data"] == 2
    assert audit["reconstruction_runs"] == 2
    assert audit["completed_reconstructions"] == 2
    assert audit["reconstructed_outcome_kinds"] == [
        "curve",
        "optimum",
    ]
    assert audit["all_completed_sources_hash_verified"] is True
    assert audit["used_for_tuning"] is True
    assert audit["eligible_for_formal_evaluation"] is False
    assert audit["formal_reconstruction_completed"] is False
    assert audit["error_count"] == 0
