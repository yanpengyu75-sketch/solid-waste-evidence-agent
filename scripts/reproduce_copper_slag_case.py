from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
REPORT_NAME = "铜渣性能约束与多指标验证阶段报告_20260713"


def run(script: str) -> None:
    command = [sys.executable, str(ROOT / "scripts" / script)]
    print("+", " ".join(command))
    subprocess.run(command, cwd=ROOT, check=True)


def render_report() -> None:
    source = ROOT / "reports" / f"{REPORT_NAME}.docx"
    output_dir = ROOT / "reports" / "render_copper_slag_report"
    shutil.rmtree(output_dir, ignore_errors=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    render_candidates = sorted(
        (
            Path.home()
            / ".codex/plugins/cache/openai-primary-runtime/documents"
        ).glob("*/skills/documents/render_docx.py")
    )
    if not render_candidates:
        raise RuntimeError("Codex render_docx.py was not found")
    renderer = render_candidates[-1]

    bundled_python = (
        Path.home()
        / ".cache/codex-runtimes/codex-primary-runtime/dependencies"
        / "python/bin/python3"
    )
    python = bundled_python if bundled_python.exists() else Path(sys.executable)

    font_cache = Path(tempfile.gettempdir()) / "fontconfig-codex-cache"
    font_cache.mkdir(parents=True, exist_ok=True)
    fontconfig = Path(tempfile.gettempdir()) / "fontconfig-macos.xml"
    fontconfig.write_text(
        """<?xml version="1.0"?>
<!DOCTYPE fontconfig SYSTEM "fonts.dtd">
<fontconfig>
  <dir>/System/Library/Fonts</dir>
  <dir>/System/Library/Fonts/Supplemental</dir>
  <dir>/Library/Fonts</dir>
  <dir>{user_fonts}</dir>
  <cachedir>{font_cache}</cachedir>
</fontconfig>
""".format(
            user_fonts=Path.home() / "Library/Fonts",
            font_cache=font_cache,
        ),
        encoding="utf-8",
    )
    environment = os.environ.copy()
    environment["FONTCONFIG_FILE"] = str(fontconfig)
    command = [
        str(python),
        str(renderer),
        str(source),
        "--output_dir",
        str(output_dir),
        "--emit_pdf",
    ]
    print("+", " ".join(command))
    subprocess.run(command, cwd=ROOT, env=environment, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Rebuild the deterministic copper-slag validation artifacts from "
            "the locally archived paper data and factor registries."
        )
    )
    parser.add_argument(
        "--render",
        action="store_true",
        help="also convert the generated DOCX report to PDF with soffice",
    )
    parser.add_argument(
        "--skip-tests",
        action="store_true",
        help="skip the dependency-free regression test suite",
    )
    arguments = parser.parse_args()

    run("build_silva2023_performance_case.py")
    run("build_copper_slag_passports.py")
    run("analyze_copper_slag_downstream.py")
    run("build_copper_slag_report_docx.py")
    if not arguments.skip_tests:
        run("run_tests.py")
    if arguments.render:
        render_report()

    print("\nCopper-slag reproduction completed.")
    print(
        ROOT
        / "results"
        / "copper_slag_performance_multiimpact_crossover.png"
    )
    print(ROOT / "results" / "copper_slag_downstream_summary.json")
    print(ROOT / "reports" / f"{REPORT_NAME}.docx")


if __name__ == "__main__":
    main()
