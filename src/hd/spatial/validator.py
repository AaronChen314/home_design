"""Spatial validation coordinator, SVG refresh, and pass auto-snapshot."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel

from hd.schema import DiagnosticIssue
from hd.spatial.rules.clearance import (
    check_door_swing_collisions,
    check_front_clearances,
    check_item_overlaps,
)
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
    return issues


def _write_snapshot(scene: ResolvedScene) -> Path:
    snap_dir = scene.state_path.parent / ".snapshots"
    snap_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    snap_path = snap_dir / f"state_pass_{ts}.json"
    snap_path.write_text(scene.variant.model_dump_json(indent=2), encoding="utf-8")
    return snap_path


def run_solve_check(state_path: Path, *, write_state: bool = True) -> ValidationReport:
    """Solve placements, validate rules, render layout_2d.svg, and snapshot on pass."""
    from hd.dwg.svg_renderer import render_layout_2d_svg

    scene = load_scene(state_path)
    scene = solve_scene(scene)
    if write_state:
        state_path.write_text(scene.variant.model_dump_json(indent=2), encoding="utf-8")

    issues = validate_scene(scene)
    errors = [iss for iss in issues if iss.severity == "error"]
    warnings = [iss for iss in issues if iss.severity == "warning"]

    svg_path = state_path.parent / "layout_2d.svg"
    render_layout_2d_svg(scene, issues, svg_path)

    snap_path: Path | None = None
    if not errors:
        snap_path = _write_snapshot(scene)

    return ValidationReport(
        ok=(len(errors) == 0),
        error_count=len(errors),
        warning_count=len(warnings),
        issues=issues,
        snapshot_path=str(snap_path) if snap_path else None,
        layout_svg_path=str(svg_path),
    )
