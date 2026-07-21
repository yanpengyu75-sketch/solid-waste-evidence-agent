from __future__ import annotations

import hashlib
from pathlib import Path

from scripts.audit_automatic_artifacts import sha256_file


def test_sha256_file_matches_reference(tmp_path: Path) -> None:
    path = tmp_path / "artifact.txt"
    path.write_bytes(b"artifact")
    assert sha256_file(path) == hashlib.sha256(b"artifact").hexdigest()
