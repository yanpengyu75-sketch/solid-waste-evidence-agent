from pathlib import Path
import json
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evaluate_decision_machine_provisional as implementation


CONFIG = ROOT / "configs/decision_method_run_v2.json"
implementation.CONFIG = CONFIG


if __name__ == "__main__":
    code = implementation.main()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    output = ROOT / config["machine_provisional_evaluation"]
    report = json.loads(output.read_text(encoding="utf-8"))
    report["evaluation_id"] = (
        "decision_machine_provisional_evaluation_v2_final20"
    )
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    raise SystemExit(code)
