from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PAPER_OUTPUT = ROOT / "outputs" / "paper_results_v1"
SUPPLEMENT_OUTPUT = ROOT / "outputs" / "supplementary_information_v1"


def run(command: list[str], *, environment: dict[str, str]) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(
        command,
        cwd=ROOT,
        env=environment,
        check=True,
    )


def parser() -> argparse.ArgumentParser:
    value = argparse.ArgumentParser(
        description=(
            "Rebuild the manuscript-facing figures, Word files, machine-"
            "readable supplement and release manifest from frozen outputs."
        )
    )
    value.add_argument("--python", default=os.environ.get("PYTHON", "python3"))
    value.add_argument("--node", default=os.environ.get("NODE", "node"))
    value.add_argument(
        "--full-tests",
        action="store_true",
        help="Run the complete pytest suite instead of release-focused tests.",
    )
    value.add_argument(
        "--require-workbook-build",
        action="store_true",
        help=(
            "Fail unless Node and @oai/artifact-tool are available to rebuild "
            "Supplementary_Tables_v1.xlsx."
        ),
    )
    return value


def main() -> int:
    args = parser().parse_args()
    environment = dict(os.environ)
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(ROOT), str(ROOT / "src")]
    )

    python_steps = [
        "scripts/build_paper_results_v1.py",
        "scripts/build_full_empirical_manuscript_v1.py",
        "scripts/build_supplementary_information_v1.py",
    ]
    for script in python_steps:
        run([args.python, script], environment=environment)

    artifact_tool = ROOT / "node_modules" / "@oai" / "artifact-tool"
    node_path = shutil.which(args.node)
    workbook_rebuilt = bool(node_path and artifact_tool.exists())
    if workbook_rebuilt:
        run(
            [node_path, "scripts/build_supplementary_tables_v1.mjs"],
            environment=environment,
        )
    elif args.require_workbook_build:
        raise SystemExit(
            "Workbook rebuild requested, but Node with "
            "@oai/artifact-tool is unavailable."
        )
    else:
        workbook = SUPPLEMENT_OUTPUT / "Supplementary_Tables_v1.xlsx"
        if not workbook.exists():
            raise SystemExit(
                "The optional workbook could not be rebuilt and the archived "
                "Supplementary_Tables_v1.xlsx is missing."
            )
        print(
            "Optional workbook rebuild skipped; using the archived XLSX and "
            "the regenerated CSV/JSON source tables.",
            flush=True,
        )

    run(
        [args.python, "scripts/finalize_supplementary_release_v1.py"],
        environment=environment,
    )
    run(
        [
            args.python,
            "scripts/audit_manuscript_release_consistency_v1.py",
        ],
        environment=environment,
    )

    tests = (
        [args.python, "-m", "pytest", "-q"]
        if args.full_tests
        else [
            args.python,
            "-m",
            "pytest",
            "-q",
            "tests/test_supplementary_information_v1.py",
            "tests/test_manuscript_results_section_v1.py",
            "tests/test_paper_claim_gate.py",
        ]
    )
    run(tests, environment=environment)

    required = [
        PAPER_OUTPUT / "full_empirical_manuscript_v1.docx",
        PAPER_OUTPUT / "source_data" / "table1_study_pipeline.csv",
        SUPPLEMENT_OUTPUT / "Supplementary_Information_v1.docx",
        SUPPLEMENT_OUTPUT / "Supplementary_Tables_v1.xlsx",
        SUPPLEMENT_OUTPUT / "supplementary_release_manifest.json",
        ROOT
        / "outputs"
        / "release_audit_v1"
        / "manuscript_si_code_consistency_audit.json",
    ]
    missing = [
        path.relative_to(ROOT).as_posix()
        for path in required
        if not path.exists() or path.stat().st_size == 0
    ]
    if missing:
        raise SystemExit(f"Missing required release artifacts: {missing}")

    print(
        json.dumps(
            {
                "status": "complete",
                "workbook_rebuilt": workbook_rebuilt,
                "full_tests": args.full_tests,
                "required_artifact_count": len(required),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
