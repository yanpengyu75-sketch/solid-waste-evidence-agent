from __future__ import annotations

import json
from pathlib import Path

from solid_waste_lci_agent.evidence_study_readiness import (
    build_evidence_study_readiness,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = (
    ROOT
    / "results/evidence_readiness_v3/prepublication_readiness_audit.json"
)


def main() -> int:
    report = build_evidence_study_readiness(ROOT)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ready_for_writing_and_figures"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
