"""Tests for Slice 0.1 extended data contracts and backward compatibility."""

from __future__ import annotations

from pathlib import Path

from hd.schema import (
    BaseShell,
    DimChainSpec,
    MepCircuit,
    MepPoint,
    MepSpec,
    Opening,
    RoomLightingSpec,
    RoomPoly,
    RoomTileSpec,
    UncertaintyNote,
    UnderlayMeta,
    VariantState,
    Wall,
)


def test_extended_schema_roundtrip() -> None:
    shell = BaseShell(
        project_name="demo",
        outer_boundary=[(0, 0), (4000, 0), (4000, 3000), (0, 3000)],
        walls=[
            Wall(id="w1", start=(0, 0), end=(4000, 0), thickness_mm=200, flush="left", bearing_source="inferred"),
        ],
        openings=[
            Opening(id="d1", kind="door", wall_id="w1", offset_mm=500, width_mm=900, height_mm=2100, swing="in_left", unsure=True),
        ],
        rooms=[
            RoomPoly(
                id="r1",
                name="客厅",
                polygon=[(0, 0), (4000, 0), (4000, 3000), (0, 3000)],
                expected_area_m2=12.0,
                lighting=RoomLightingSpec(spacing_x_mm=1200, spacing_y_mm=1200, wall_offset_mm=600, fit="even"),
                tile=RoomTileSpec(width_mm=800, height_mm=800, pattern="half", angle_deg=45.0),
            )
        ],
        dim_chains=[DimChainSpec(name="南墙轴线", axis="x", scan_coord_mm=0.0, start_mm=0.0, segments_mm=[4000.0], ref="center")],
        uncertainties=[UncertaintyNote(id="u1", category="bearing", target_id="w1", message="承重待物业复核", assumption="暂按承重")],
        underlay_meta=UnderlayMeta(image_path="inputs/raw.jpg", quality_grade="photo_ref", mm_per_px=10.0, origin_mm=(0.0, 0.0)),
    )
    loaded_shell = BaseShell.model_validate_json(shell.model_dump_json())
    assert loaded_shell.walls[0].flush == "left"
    assert loaded_shell.openings[0].unsure is True
    assert loaded_shell.rooms[0].lighting is not None and loaded_shell.rooms[0].lighting.fit == "even"
    assert loaded_shell.rooms[0].tile is not None and loaded_shell.rooms[0].tile.pattern == "half"
    assert loaded_shell.underlay_meta is not None and loaded_shell.underlay_meta.quality_grade == "photo_ref"

    state = VariantState(
        variant_id="v1",
        base_shell_path="../../base/base_shell.json",
        mep=MepSpec(
            points=[
                MepPoint(id="l1", kind="downlight", room_id="r1", position_mm=(2000, 1500), z_mm=2600, circuit_id="L1"),
                MepPoint(id="sw1", kind="switch1", room_id="r1", position_mm=(1600, 100), z_mm=1300, links=["l1"], circuit_id="L1"),
            ],
            circuits=[MepCircuit(id="L1", system="light", routing="ceiling")],
        ),
        uncertainties=[UncertaintyNote(id="u2", category="height", message="梁底标高待实测")],
    )
    loaded_state = VariantState.model_validate_json(state.model_dump_json())
    assert loaded_state.mep is not None and len(loaded_state.mep.points) == 2
    assert loaded_state.mep.circuits[0].system == "light"


def test_existing_project_backward_compatible() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    base_files = sorted((repo_root / "projects").glob("*/base/base_shell.json"))
    state_files = sorted((repo_root / "projects").glob("*/variants/*/state.json"))
    assert base_files and state_files
    for bf in base_files:
        shell = BaseShell.model_validate_json(bf.read_text(encoding="utf-8"))
        if bf.parent.parent.name == "project_01":
            assert shell.dim_chains is None
            assert shell.underlay_meta is None
    for sf in state_files:
        state = VariantState.model_validate_json(sf.read_text(encoding="utf-8"))
        if sf.parents[2].name == "project_01":
            assert state.mep is None
