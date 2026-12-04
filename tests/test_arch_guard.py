"""Tests for scripts/arch_guard.py."""

from __future__ import annotations

import importlib.util
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
GUARD_PATH = REPO_ROOT / "scripts" / "arch_guard.py"

spec = importlib.util.spec_from_file_location("arch_guard", GUARD_PATH)
assert spec and spec.loader
arch_guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arch_guard)


def test_repo_passes_arch_guard() -> None:
    violations = arch_guard.run_guard(REPO_ROOT)
    assert violations == [], f"Unexpected violations: {violations}"


def test_arch_guard_catches_all_violation_types(tmp_path: Path) -> None:
    bad_imports = tmp_path / "bad_imports.py"
    bad_imports.write_text("import fastapi\nfrom openai import OpenAI\n", encoding="utf-8")
    v_imp = arch_guard.check_file(bad_imports)
    assert len(v_imp) == 2

    bad_except = tmp_path / "bad_except.py"
    bad_except.write_text(
        "def f():\n    try:\n        x = 1\n    except Exception:\n        pass\n"
        "def g():\n    try:\n        x = 1\n    except:\n        return 0\n",
        encoding="utf-8",
    )
    v_exc = arch_guard.check_file(bad_except)
    assert len(v_exc) == 2

    bad_cls = tmp_path / "bad_cls.py"
    bad_cls.write_text("class BaseSolver:\n    pass\nclass AbstractRule:\n    pass\n", encoding="utf-8")
    v_cls = arch_guard.check_file(bad_cls)
    assert len(v_cls) == 2

    too_long = tmp_path / "too_long.py"
    too_long.write_text("\n".join(["x = 1"] * 305), encoding="utf-8")
    v_len = arch_guard.check_file(too_long, check_line_limit=True)
    assert len(v_len) == 1
