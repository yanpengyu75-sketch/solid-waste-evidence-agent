from __future__ import annotations

from scripts.freeze_claim_external_challenge import normalise_doi


def test_normalise_doi_removes_filename_suffix_and_punctuation() -> None:
    assert normalise_doi(
        "10.1038/S41467-026-70412-4.PDF,"
    ) == "10.1038/s41467-026-70412-4"
