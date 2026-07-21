from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def save_audit(record: dict[str, Any], path: str | Path) -> Path:
    output = Path(path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(record, ensure_ascii=False, indent=2, default=lambda x: x.__dict__), encoding="utf-8")
    return output
