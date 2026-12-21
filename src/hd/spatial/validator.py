"""Spatial validation coordinator, SVG refresh, and pass auto-snapshot."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import shutil

from pydantic import BaseModel

from hd.schema import DiagnosticIssue, VariantState
from hd.spatial.rules.clearance import (
    check_door_swing_collisions,
    check_front_clearances,
    check_item_overlaps,
)
from hd.spatial.rules.dim_chains import check_dim_chains
from hd.spatial.rules.ergo_extra import check_ergo_extra_rules
from hd.spatial.rules.mep_cross_trade import check_mep_cross_trade_rules
from hd.spatial.rules.mep_rules import check_mep_rules
from hd.spatial.rules.vertical_3d import check_vertical_3d_rules
from hd.spatial.rules.wall_integrity import (
    check_floor_closure,
    check_load_bearing_demolition,
    check_wall_and_boundary_collisions,
)
from hd.spatial.solver import ResolvedScene, load_scene, solve_scene


class ValidationReport(BaseModel):
    """Structured result returned by validate_scene."""

    ok: bool
    error_count: int
    warning_count: int
    issues: list[DiagnosticIssue]
    snapshot_path: str | None = None
    layout_svg_path: str | None = None


def validate_scene(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Run all deterministic spatial rules and return combined issues."""
    issues: list[DiagnosticIssue] = []
    issues.extend(check_load_bearing_demolition(scene))
    issues.extend(check_wall_and_boundary_collisions(scene))
    issues.extend(check_item_overlaps(scene))
    issues.extend(check_door_swing_collisions(scene))
    issues.extend(check_front_clearances(scene))
    issues.extend(check_floor_closure(scene))
    issues.extend(check_vertical_3d_rules(scene))
    issues.extend(check_ergo_extra_rules(scene))
    issues.extend(check_dim_chains(scene))
    issues.extend(check_mep_rules(scene))
    issues.extend(check_mep_cross_trade_rules(scene))
    return issues


def _check_snapshot_count_drop(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Warn if active walls or scene items dropped compared to the latest pass snapshot."""
    snap_dir = scene.state_path.parent / ".snapshots"
    if not snap_dir.is_dir():
        return []
    snaps = sorted(p for p in snap_dir.glob("state_pass_*.json") if p.is_file())
    if not snaps:
        return []
    prev = VariantState.model_validate_json(snaps[-1].read_text(encoding="utf-8"))
    issues: list[DiagnosticIssue] = []
    if len(scene.variant.items) < len(prev.items):
        issues.append(
            DiagnosticIssue(
                code="COUNT_DROP_WARNING",
                severity="warning",
                message=(
                    f"构件数由上次快照 {len(prev.items)} 降至 {len(scene.variant.items)}，"
                    "请确认是有意删除而非误覆盖丢失"
                ),
                fix_suggestions=["核对 state.json 变更记录或用 hd item-patch 做局部修补"],
            )
        )
    prev_net = len(prev.new_walls) - len(prev.demolished_wall_ids)
    cur_net = len(scene.variant.new_walls) - len(scene.variant.demolished_wall_ids)
    if cur_net < prev_net:
        issues.append(
            DiagnosticIssue(
                code="COUNT_DROP_WARNING",
                severity="warning",
                message=(
                    f"新建/保留墙净数量较上次快照减少 {prev_net - cur_net} 面，"
                    "请确认拆改列表无误删"
                ),
                fix_suggestions=["检查 demolished_wall_ids 与 new_walls 变动"],
            )
        )
    return issues


def _write_snapshot(scene: ResolvedScene, *, passed: bool, svg_path: Path) -> Path:
    snap_dir = scene.state_path.parent / ".snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    tag = "pass" if passed else "fail"
    snap_path = snap_dir / f"state_{tag}_{ts}.json"
    snap_path.write_text(scene.variant.model_dump_json(indent=2), encoding="utf-8")
    png_path = svg_path.with_suffix(".png")
    if png_path.exists():
        shutil.copy2(png_path, snap_dir / f"layout_{tag}_{ts}.png")
    elif svg_path.exists():
        shutil.copy2(svg_path, snap_dir / f"layout_{tag}_{ts}.svg")
    return snap_path


def run_solve_check(state_path: Path, *, write_state: bool = True) -> ValidationReport:
    """Solve placements, validate rules, render layout_2d.svg, and archive state + drawing snapshots."""
    from hd.dwg.svg_renderer import render_layout_2d_svg

    scene = load_scene(state_path)
    scene = solve_scene(scene)
    if write_state:
        state_path.write_text(scene.variant.model_dump_json(indent=2), encoding="utf-8")

    issues = validate_scene(scene)
    issues.extend(_check_snapshot_count_drop(scene))
    errors = [iss for iss in issues if iss.severity == "error"]
    warnings = [iss for iss in issues if iss.severity == "warning"]

    svg_path = state_path.parent / "layout_2d.svg"
    render_layout_2d_svg(scene, issues, svg_path)
    snap_path = _write_snapshot(scene, passed=(len(errors) == 0), svg_path=svg_path)

    return ValidationReport(
        ok=(len(errors) == 0),
        error_count=len(errors),
        warning_count=len(warnings),
        issues=issues,
        snapshot_path=str(snap_path),
        layout_svg_path=str(svg_path),
    )
