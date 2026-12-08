"""Structured dimension-chain tick reconciliation and drawing self-conflict detection."""

from __future__ import annotations

from hd.schema import DiagnosticIssue, DimChainSpec, Opening, Wall
from hd.spatial.geom import wall_unit_vectors
from hd.spatial.solver import ResolvedScene


def _ticks_of(chain: DimChainSpec) -> list[float]:
    ticks = [float(chain.start_mm)]
    for seg in chain.segments_mm:
        ticks.append(ticks[-1] + float(seg))
    return ticks


def _extract_axis_features(
    walls: list[Wall],
    openings: list[Opening],
    axis: str,
    scan_coord: float,
) -> list[tuple[float, str]]:
    """Collect wall centerlines, wall faces, wall ends, and opening edges intersecting `scan_coord`."""
    ax = 0 if axis == "x" else 1
    oth = 1 - ax
    ops_by_wall: dict[str, list[Opening]] = {}
    for op in openings:
        ops_by_wall.setdefault(op.wall_id, []).append(op)

    feats: list[tuple[float, str]] = []
    for wall in walls:
        _, ux, uy, _, _ = wall_unit_vectors(wall)
        u = (ux, uy)
        ht = wall.thickness_mm / 2.0
        # Perpendicular wall crosses the measurement axis
        if abs(u[ax]) < 0.02:
            lo = min(wall.start[oth], wall.end[oth]) - ht - 5.0
            hi = max(wall.start[oth], wall.end[oth]) + ht + 5.0
            if lo <= scan_coord <= hi:
                center = (wall.start[ax] + wall.end[ax]) / 2.0
                feats.append((center, "墙中线"))
                feats.append((center - ht, "墙面"))
                feats.append((center + ht, "墙面"))
        # Parallel wall runs along the measurement axis
        elif abs(u[oth]) < 0.02:
            wall_oth = (wall.start[oth] + wall.end[oth]) / 2.0
            if abs(wall_oth - scan_coord) <= ht + 10.0:
                feats.append((wall.start[ax], "墙端"))
                feats.append((wall.end[ax], "墙端"))
                for op in ops_by_wall.get(wall.id, []):
                    p0 = wall.start[ax] + u[ax] * op.offset_mm
                    p1 = wall.start[ax] + u[ax] * (op.offset_mm + op.width_mm)
                    feats.append((p0, f"{op.kind}边"))
                    feats.append((p1, f"{op.kind}边"))
    return feats


def check_dim_chains(scene: ResolvedScene) -> list[DiagnosticIssue]:
    """Reconcile BaseShell.dim_chains ticks against modeled geometry and flag drawing self-conflicts."""
    chains = scene.base_shell.dim_chains
    if not chains:
        return []

    issues: list[DiagnosticIssue] = []
    walls = scene.base_shell.walls
    openings = scene.base_shell.openings

    for chain in chains:
        feats = _extract_axis_features(walls, openings, chain.axis, chain.scan_coord_mm)
        if chain.ref == "center":
            feats = [f for f in feats if f[1] == "墙中线"]
        elif chain.ref == "face":
            feats = [f for f in feats if f[1] != "墙中线"]

        ticks = _ticks_of(chain)
        for idx, tk in enumerate(ticks):
            if not feats:
                issues.append(
                    DiagnosticIssue(
                        code="DIM_CHAIN_MISMATCH",
                        severity="warning",
                        items=[chain.name],
                        actual_mm=None,
                        required_mm=tk,
                        message=f"尺寸链 '{chain.name}' 在扫描线 {chain.scan_coord_mm}mm 处未匹配到任何墙体特征",
                        fix_suggestions=[f"检查尺寸链 '{chain.name}' 的 scan_coord_mm 是否穿过目标墙体"],
                    )
                )
                break
            near_val, near_kind = min(feats, key=lambda f: abs(f[0] - tk))
            diff = round(near_val - tk, 1)
            if abs(diff) > chain.tolerance_mm:
                seg_hint = f"（该段标注 {chain.segments_mm[idx - 1]}mm）" if idx > 0 else ""
                issues.append(
                    DiagnosticIssue(
                        code="DIM_CHAIN_MISMATCH",
                        severity="warning",
                        items=[chain.name],
                        actual_mm=round(near_val, 1),
                        required_mm=round(tk, 1),
                        message=(
                            f"尺寸链 '{chain.name}' 第 {idx} 刻度 {chain.axis}={round(tk, 1)}mm："
                            f"模型最近 {near_kind} 在 {round(near_val, 1)}mm（差 {diff:+.1f}mm）{seg_hint}"
                        ),
                        fix_suggestions=[
                            f"核对对应墙体中线/墙厚是否偏移 {abs(diff):.0f}mm，或确认 ref='{chain.ref}' 口径是否正确",
                        ],
                    )
                )

    seen_conflicts: set[tuple[str, str, float, float]] = set()
    for i in range(len(chains)):
        for j in range(i + 1, len(chains)):
            c1, c2 = chains[i], chains[j]
            if c1.axis != c2.axis:
                continue
            for p in _ticks_of(c1):
                for q in _ticks_of(c2):
                    delta = round(abs(p - q), 1)
                    if 1.0 <= delta <= 60.0:
                        key = (c1.name, c2.name, round(p, 1), round(q, 1))
                        if key in seen_conflicts:
                            continue
                        seen_conflicts.add(key)
                        issues.append(
                            DiagnosticIssue(
                                code="DIM_CHAIN_CONFLICT",
                                severity="warning",
                                items=[c1.name, c2.name],
                                actual_mm=delta,
                                required_mm=0.0,
                                message=(
                                    f"原图尺寸链自相矛盾：'{c1.name}' 刻度 {round(p, 1)}mm 与 "
                                    f"'{c2.name}' 刻度 {round(q, 1)}mm 相差 {delta}mm"
                                ),
                                fix_suggestions=[
                                    "将矛盾记录写入 BaseShell.uncertainties（category='dim_conflict'）并注明建模基准",
                                ],
                            )
                        )
    return issues
