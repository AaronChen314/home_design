"""Tests for Phase 3 MEP rules, Sheet 06 DXF export, and point-based quotation takeoff."""

from __future__ import annotations

import json
from pathlib import Path

import ezdxf

from hd.exporters.dwg_mep_sheet import MEP_SHEET_TITLE
from hd.exporters.to_dwg import export_layered_dxf
from hd.quotation.takeoff import compute_hardscape_and_material_takeoff
from hd.spatial.solver import load_scene, solve_scene
from hd.spatial.validator import run_solve_check


def _make_mep_project(tmp_path: Path, mep_payload: dict[str, object]) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v_mep"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "project_name": "MepDemo",
        "outer_boundary": [[0.0, 0.0], [8200.0, 0.0], [8200.0, 4200.0], [0.0, 4200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [8100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [8100.0, 100.0], "end": [8100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [8100.0, 4100.0], "end": [100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_mid", "start": [5100.0, 100.0], "end": [5100.0, 4100.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "openings": [
            {"id": "d_entry", "kind": "door", "wall_id": "w_s", "offset_mm": 400.0, "width_mm": 900.0, "height_mm": 2100.0, "swing": "in_left"},
            {"id": "d_bath", "kind": "door", "wall_id": "w_mid", "offset_mm": 500.0, "width_mm": 800.0, "height_mm": 2100.0, "swing": "in_left"},
        ],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r_liv", "name": "客厅", "polygon": [[200.0, 200.0], [5040.0, 200.0], [5040.0, 4000.0], [200.0, 4000.0]]},
            {"id": "r_bath", "name": "主卫", "polygon": [[5160.0, 200.0], [8000.0, 200.0], [8000.0, 4000.0], [5160.0, 4000.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    state = {
        "schema_version": "1.0",
        "variant_id": "v_mep",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {"id": "wc_1", "name": "智能马桶", "category": "sanitary", "room_id": "r_bath", "size_mm": [400.0, 680.0, 740.0], "placement": {"mode": "absolute", "position_mm": [7500.0, 2600.0, 0.0]}},
        ],
        "mep": mep_payload,
    }
    sp = var_dir / "state.json"
    sp.write_text(json.dumps(state), encoding="utf-8")
    return sp


def test_mep_rules_catch_defects(tmp_path: Path) -> None:
    bad_mep = {
        "points": [
            {"id": "l_liv", "kind": "downlight", "room_id": "r_liv", "position_mm": [2500.0, 2000.0], "z_mm": 2600.0},
            # Switch placed right inside d_entry swing sector (x=500..1400, y=200..1100)
            {"id": "sw_behind", "kind": "switch1", "room_id": "r_liv", "position_mm": [700.0, 450.0], "z_mm": 1300.0, "links": []},
            # Non-waterproof socket in bath
            {"id": "sock_bath_bad", "kind": "socket", "room_id": "r_bath", "position_mm": [6000.0, 300.0], "z_mm": 120.0},
        ],
        "circuits": [],
    }
    sp = _make_mep_project(tmp_path, bad_mep)
    rep = run_solve_check(sp)
    codes = {i.code for i in rep.issues}
    assert not rep.ok
    assert "MEP_SWITCH_BEHIND_DOOR" in codes
    assert "MEP_BATH_NON_WATERPROOF_SOCKET" in codes
    assert "MEP_UNLINKED_LIGHT" in codes
    assert "MEP_SWITCH_NO_LINKS" in codes
    assert "MEP_HEIGHT_OUT_OF_RANGE" in codes
    assert "MEP_MISSING_PANEL" in codes


def test_mep_clean_passes_exports_sheet6_and_drives_takeoff(tmp_path: Path) -> None:
    good_mep = {
        "circuits": [
            {"id": "L1", "system": "light", "wire_spec": "BV 2.5mm²", "breaker_spec": "C16 1P+N", "routing": "ceiling"},
            {"id": "S1", "system": "power", "wire_spec": "BV 2.5mm²", "breaker_spec": "C16 30mA", "routing": "floor"},
            {"id": "B1", "system": "power", "wire_spec": "BV 4mm²", "breaker_spec": "C20 30mA", "routing": "ceiling"},
        ],
        "points": [
            {"id": "p_main", "kind": "panel", "room_id": "r_liv", "position_mm": [300.0, 3500.0], "z_mm": 1700.0},
            {"id": "p_weak", "kind": "weak_panel", "room_id": "r_liv", "position_mm": [300.0, 2800.0], "z_mm": 400.0},
            {"id": "l_liv", "kind": "light", "room_id": "r_liv", "position_mm": [2600.0, 2100.0], "z_mm": 2650.0, "circuit_id": "L1"},
            {"id": "l_bath", "kind": "downlight", "room_id": "r_bath", "position_mm": [6500.0, 2100.0], "z_mm": 2450.0, "circuit_id": "L1"},
            # Handle side of d_entry (offset 400 + width 900 = 1300 -> x=1600, well outside swing!)
            {"id": "sw_liv", "kind": "switch1", "room_id": "r_liv", "position_mm": [1650.0, 260.0], "z_mm": 1300.0, "links": ["l_liv"], "circuit_id": "L1"},
            {"id": "sw_bath", "kind": "switch1", "room_id": "r_liv", "position_mm": [4950.0, 400.0], "z_mm": 1300.0, "links": ["l_bath"], "circuit_id": "L1"},
            {"id": "s1", "kind": "socket", "room_id": "r_liv", "position_mm": [2200.0, 260.0], "z_mm": 300.0, "circuit_id": "S1"},
            {"id": "s2", "kind": "socket", "room_id": "r_liv", "position_mm": [3000.0, 260.0], "z_mm": 300.0, "circuit_id": "S1"},
            {"id": "s3", "kind": "socket", "room_id": "r_liv", "position_mm": [2200.0, 3900.0], "z_mm": 300.0, "circuit_id": "S1"},
            {"id": "s4", "kind": "socket_usb", "room_id": "r_liv", "position_mm": [3200.0, 3900.0], "z_mm": 300.0, "circuit_id": "S1"},
            {"id": "sb1", "kind": "socket_wp", "room_id": "r_bath", "position_mm": [6200.0, 3850.0], "z_mm": 1300.0, "circuit_id": "B1"},
            {"id": "c_wc", "kind": "cold", "room_id": "r_bath", "position_mm": [7850.0, 3200.0], "z_mm": 250.0},
        ],
    }
    sp = _make_mep_project(tmp_path, good_mep)
    rep = run_solve_check(sp)
    assert rep.ok, f"Unexpected MEP issues: {[i.model_dump() for i in rep.issues]}"
    assert not any(i.code.startswith("MEP_") for i in rep.issues)

    # Sheet 06 appended in DXF
    scene = solve_scene(load_scene(sp))
    dxf_res = export_layered_dxf(scene, tmp_path / "exports")
    assert MEP_SHEET_TITLE in dxf_res["sheet_titles"]  # type: ignore[operator]
    doc = ezdxf.readfile(str(dxf_res["five_sheet_dxf_path"]))
    msp = doc.modelspace()
    texts = [e.dxf.text for e in msp if e.dxftype() == "TEXT"]
    assert MEP_SHEET_TITLE in texts
    assert any("配电与水路回路表" in t for t in texts)
    assert any(e.dxf.layer == "E-MEP-LIGHT" for e in msp)
    assert any(e.dxf.layer == "P-MEP-COLD" for e in msp)

    # Takeoff uses exact MEP point count (2 switches + 5 sockets = 7 wall-box points)
    lines = compute_hardscape_and_material_takeoff(scene)
    pkg = next(ln for ln in lines if ln.rate_key == "mm_switch_socket_pkg")
    assert pkg.quantity == 7.0
    assert "VariantState.mep" in pkg.formula
    mep_hs = next(ln for ln in lines if ln.rate_key == "hs_mep_plumb_elec")
    assert "3回路" in mep_hs.formula
