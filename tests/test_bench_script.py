"""Tests for Slice 1.3 regression benchmark script."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path


def _load_bench_module():
    repo_root = Path(__file__).resolve().parent.parent
    spec = importlib.util.spec_from_file_location("hd_bench", repo_root / "scripts" / "bench.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bench_runs_and_diffs_baseline(tmp_path: Path) -> None:
    proj = tmp_path / "projects" / "demo_p"
    (proj / "base").mkdir(parents=True)
    (proj / "variants" / "v1").mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "project_name": "demo_p",
        "outer_boundary": [[0.0, 0.0], [4200.0, 0.0], [4200.0, 3200.0], [0.0, 3200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [4100.0, 100.0], "end": [4100.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4100.0, 3100.0], "end": [100.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 3100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [],
        "fixed_obstacles": [],
        "rooms": [{"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [4000.0, 200.0], [4000.0, 3000.0], [200.0, 3000.0]]}],
    }
    (proj / "base" / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    (proj / "variants" / "v1" / "state.json").write_text(
        json.dumps({"schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json", "items": []}),
        encoding="utf-8",
    )

    bench = _load_bench_module()
    out_dir = tmp_path / ".bench"
    res1 = bench.run_benchmark(tmp_path / "projects", out_dir)
    assert res1["summary"]["ok"] is True
    assert res1["summary"]["case_count"] == 1
    assert (out_dir / "bench.json").is_file()
    assert (out_dir / "bench.txt").is_file()

    res2 = bench.run_benchmark(tmp_path / "projects", out_dir)
    assert res2["summary"]["ok"] is True
    assert (out_dir / "bench_prev.json").is_file()
