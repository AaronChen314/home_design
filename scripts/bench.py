"""Regression benchmark runner across accepted projects under `projects/`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from hd.quotation.engine import run_shanghai_quotation
from hd.spatial.validator import run_solve_check


def _discover_variants(projects_root: Path) -> list[Path]:
    return sorted(p for p in projects_root.glob("*/variants/*/state.json") if p.is_file())


def _eval_variant(state_path: Path, tmp_quote_dir: Path) -> dict[str, object]:
    proj_name = state_path.parents[2].name
    var_name = state_path.parent.name
    key = f"{proj_name}/{var_name}"
    rep = run_solve_check(state_path, write_state=False)
    q_dir = tmp_quote_dir / f"{proj_name}_{var_name}"
    q_res = run_shanghai_quotation(state_path, q_dir)
    return {
        "case": key,
        "ok": rep.ok,
        "errors": rep.error_count,
        "warnings": rep.warning_count,
        "grand_total_rmb": float(q_res["grand_total"]),  # type: ignore[arg-type]
        "net_area_m2": float(q_res["net_floor_area_m2"]),  # type: ignore[arg-type]
    }


def _arrow(cur: float, prev: float, lower_is_better: bool) -> str:
    if abs(cur - prev) < 1e-6:
        return ""
    better = (cur < prev) if lower_is_better else (cur > prev)
    return "↑" if better else "↓"


def run_benchmark(projects_root: Path, out_dir: Path) -> dict[str, object]:
    """Run regression benchmark over all project variants and diff against prior bench.json."""
    if not projects_root.is_dir():
        raise FileNotFoundError(f"Projects directory not found: {projects_root}")
    variants = _discover_variants(projects_root)
    if not variants:
        raise ValueError(f"No variants found under {projects_root}")

    out_dir.mkdir(parents=True, exist_ok=True)
    prev_path = out_dir / "bench.json"
    prev_map: dict[str, dict[str, object]] = {}
    if prev_path.is_file():
        prev_data = json.loads(prev_path.read_text(encoding="utf-8"))
        prev_map = {str(r["case"]): r for r in prev_data.get("rows", [])}

    rows = [_eval_variant(vp, out_dir / "_tmp_quotes") for vp in variants]
    lines = ["案例".ljust(32) + "状态".rjust(6) + "错误".rjust(8) + "警告".rjust(8) + "面积㎡".rjust(10) + "总预算¥".rjust(14)]
    for row in rows:
        case = str(row["case"])
        old = prev_map.get(case)
        err_s = f"{row['errors']}" + (_arrow(float(row["errors"]), float(old["errors"]), True) if old else "")  # type: ignore[arg-type]
        warn_s = f"{row['warnings']}" + (_arrow(float(row["warnings"]), float(old["warnings"]), True) if old else "")  # type: ignore[arg-type]
        st_s = "PASS" if row["ok"] else "FAIL"
        lines.append(
            f"{case[:30].ljust(32)}{st_s.rjust(6)}{err_s.rjust(8)}{warn_s.rjust(8)}"
            f"{float(row['net_area_m2']):10.2f}{float(row['grand_total_rmb']):14.2f}"
        )

    table = "\n".join(lines)
    (out_dir / "bench.txt").write_text(table + "\n", encoding="utf-8")
    summary = {
        "ok": all(bool(r["ok"]) for r in rows),
        "case_count": len(rows),
        "total_errors": sum(int(r["errors"]) for r in rows),  # type: ignore[arg-type]
        "total_warnings": sum(int(r["warnings"]) for r in rows),  # type: ignore[arg-type]
        "rows": rows,
    }
    if prev_path.is_file():
        prev_path.replace(out_dir / "bench_prev.json")
    prev_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"summary": summary, "table": table}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run regression benchmark across accepted home_design projects.")
    ap.add_argument("--projects", type=Path, default=Path("projects"))
    ap.add_argument("--out", type=Path, default=Path(".bench"))
    args = ap.parse_args(argv)
    res = run_benchmark(args.projects, args.out)
    print(res["table"])
    return 0 if res["summary"]["ok"] else 1  # type: ignore[index]


if __name__ == "__main__":
    raise SystemExit(main())
