from pathlib import Path
import json
import sys


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import evaluate_decision_human_reference as implementation


CONFIG = ROOT / "configs/decision_method_run_v2.json"
implementation.CONFIG = CONFIG


if __name__ == "__main__":
    code = implementation.main()
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    output = ROOT / config["human_reference_evaluation"]
    if output.exists():
        report = json.loads(output.read_text(encoding="utf-8"))
        report["evaluation_id"] = (
            "decision_human_reference_evaluation_v2_final20"
        )
        report["expected_item_count"] = int(
            config["expected_item_count"]
        )
        output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
    raise SystemExit(code)
