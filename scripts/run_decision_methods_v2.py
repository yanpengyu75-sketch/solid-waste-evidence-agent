from pathlib import Path
import json
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_decision_methods as implementation


CONFIG = ROOT / "configs/decision_method_run_v2.json"
implementation.CONFIG = CONFIG


if __name__ == "__main__":
    code = implementation.main()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    audit_path = ROOT / config["method_batch_audit"]
    if audit_path.exists():
        audit = json.loads(audit_path.read_text(encoding="utf-8"))
        audit["audit_id"] = "decision_method_batch_run_v2_final20"
        audit_path.write_text(
            json.dumps(audit, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    raise SystemExit(code)
