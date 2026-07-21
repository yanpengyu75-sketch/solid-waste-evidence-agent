from __future__ import annotations

import json
from pathlib import Path

from solid_waste_lci_agent.study_tracks import validate_study_tracks


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/two_track_study_guardrails_v1.json"
OUTPUT = ROOT / "results/study_tracks_v1/guardrail_audit.json"


def main() -> int:
    guardrails = json.loads(CONFIG.read_text(encoding="utf-8"))
    report = validate_study_tracks(guardrails, root=ROOT)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
