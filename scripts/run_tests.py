from __future__ import annotations

import importlib.util
import inspect
import pathlib
import sys
import traceback


ROOT = pathlib.Path(__file__).resolve().parents[1]
TEST_DIR = ROOT / "tests"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    """Run the small assert-based test suite without requiring pytest.

    Pytest remains supported, but this runner makes the repository testable in
    a clean scientific-computing environment where pytest is not installed.
    """

    try:
        import pytest
    except ImportError:
        pytest = None
    if pytest is not None:
        return int(pytest.main([str(TEST_DIR), "-q"]))

    passed: list[str] = []
    failed: list[str] = []
    skipped: list[str] = []
    for test_file in sorted(TEST_DIR.glob("test_*.py")):
        module_name = test_file.stem
        specification = importlib.util.spec_from_file_location(
            module_name, test_file
        )
        if specification is None or specification.loader is None:
            raise RuntimeError(f"Cannot load {test_file}")
        module = importlib.util.module_from_spec(specification)
        specification.loader.exec_module(module)
        for attribute in sorted(dir(module)):
            function = getattr(module, attribute)
            if not attribute.startswith("test_") or not callable(function):
                continue
            label = f"{module_name}.{attribute}"
            if inspect.signature(function).parameters:
                skipped.append(label)
                print(
                    f"SKIP {label} (requires pytest fixture support)"
                )
                continue
            try:
                function()
            except Exception:
                failed.append(label)
                print(f"FAIL {label}")
                traceback.print_exc()
            else:
                passed.append(label)
                print(f"PASS {label}")

    print(
        f"\n{len(passed)} passed, {len(failed)} failed, "
        f"{len(skipped)} skipped"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
