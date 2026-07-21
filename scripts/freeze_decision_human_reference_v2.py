from pathlib import Path
import json
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import freeze_decision_human_reference as implementation


CONFIG = ROOT / "configs/decision_method_run_v2.json"
implementation.CONFIG = CONFIG


if __name__ == "__main__":
    code = implementation.main()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    audit_path = ROOT / config["human_reference_freeze_audit"]
    if audit_path.exists():
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        audit["audit_id"] = (
            "decision_human_reference_freeze_audit_v2_final20"
        )
        audit["expected_item_count_configured"] = int(
            config["expected_item_count"]
        )
        audit_path.write_text(
            json.dumps(audit, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    frozen_path = ROOT / config["human_reference_frozen"]
    if frozen_path.exists():
        frozen = json.loads(frozen_path.read_text(encoding="utf-8"))
        frozen["reference_id"] = (
            "decision_human_reference_v2_final20"
        )
        frozen_path.write_text(
            json.dumps(frozen, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    raise SystemExit(code)
