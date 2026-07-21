from pathlib import Path
import json
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import freeze_decision_agent_inputs as implementation


implementation.CONFIG = ROOT / "configs/decision_method_run_v2.json"


if __name__ == "__main__":
    code = implementation.main()
    config = json.loads(
        (ROOT / "configs/decision_method_run_v2.json").read_text(
            encoding="utf-8"
        )
    )
    output = ROOT / config["agent_input_freeze_audit"]
    report = json.loads(output.read_text(encoding="utf-8"))
    report["audit_id"] = "decision_agent_input_freeze_v2_final20"
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    raise SystemExit(code)
