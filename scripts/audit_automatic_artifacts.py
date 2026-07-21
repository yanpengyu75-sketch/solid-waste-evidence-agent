from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "results/automation_before_human_v1"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    expected = [
        *sorted(
            (
                ROOT / "results/formal_generic_evaluation_v1"
            ).glob("*/run_result.json")
        ),
        ROOT
        / "results/formal_generic_evaluation_v1"
        / "evaluation/machine_prediction_fields.csv",
        *sorted(
            (
                ROOT / "results/cementitious_development"
            ).glob("*/*/run_result.json")
        ),
        ROOT
        / "outputs/final_human_packet_v1"
        / "最终人工填写包_v1.xlsx",
        ROOT / "configs/formal_generic_evaluation_run_v1.json",
        ROOT / "configs/cementitious_development_run_v1.json",
    ]
    rows = []
    missing = []
    for path in expected:
        if not path.exists():
            missing.append(str(path.relative_to(ROOT)))
            continue
        rows.append(
            {
                "path": str(path.relative_to(ROOT)),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
        )
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with (OUTPUT / "artifact_manifest.csv").open(
        "w",
        newline="",
        encoding="utf-8",
    ) as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=["path", "bytes", "sha256"],
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)
    formal_runs = sum(
        row["path"].startswith(
            "results/formal_generic_evaluation_v1/"
        )
        and row["path"].endswith("/run_result.json")
        for row in rows
    )
    cementitious_runs = sum(
        row["path"].startswith("results/cementitious_development/")
        and row["path"].endswith("/run_result.json")
        for row in rows
    )
    report = {
        "status": "complete" if not missing else "incomplete",
        "hashed_artifacts": len(rows),
        "missing_artifacts": missing,
        "formal_generic_run_results": formal_runs,
        "cementitious_run_results": cementitious_runs,
        "human_workbook_hashed": any(
            row["path"].endswith("最终人工填写包_v1.xlsx")
            for row in rows
        ),
    }
    (OUTPUT / "artifact_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not missing else 2


if __name__ == "__main__":
    raise SystemExit(main())
