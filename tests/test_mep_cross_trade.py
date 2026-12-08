"""Unit tests for cross-trade GB MEP rules (GB 51348 / JGJ 242 / GB 55009 / GB 50327 / GB 50242 / GB 50015)."""

from __future__ import annotations

import json
from pathlib import Path

from hd.spatial.validator import run_solve_check


def _make_project(
    tmp_path: Path,
    items: list[dict[str, object]],
    mep_payload: dict[str, object],
) -> Path:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v_cross"
    base_dir.mkdir(parents=True)
    var_dir.mkdir(parents=True)
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "project_name": "CrossTradeDemo",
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
            {"id": "d_kit", "kind": "door", "wall_id": "w_mid", "offset_mm": 500.0, "width_mm": 800.0, "height_mm": 2100.0, "swing": "in_left"},
        ],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r_liv", "name": "客厅", "polygon": [[200.0, 200.0], [5040.0, 200.0], [5040.0, 4000.0], [200.0, 4000.0]]},
            {"id": "r_kit", "name": "厨房", "polygon": [[5160.0, 200.0], [8000.0, 200.0], [8000.0, 4000.0], [5160.0, 4000.0]]},
        ],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    state = {
        "schema_version": "1.0",
        "variant_id": "v_cross",
        "base_shell_path": "../../base/base_shell.json",
        "items": items,
        "mep": mep_payload,
    }
    sp = var_dir / "state.json"
    sp.write_text(json.dumps(state), encoding="utf-8")
    return sp


def test_panel_gas_hot_cold_and_blocked_item_rules(tmp_path: Path) -> None:
    items = [
        {
            "id": "cab_wardrobe",
            "name": "通顶衣柜",
            "category": "wardrobe",
            "room_id": "r_liv",
            "size_mm": [1600.0, 600.0, 2400.0],
            "placement": {"mode": "absolute", "position_mm": [2800.0, 3650.0, 0.0]},
        },
        {
            "id": "sink_kit",
            "name": "厨房水槽",
            "category": "sanitary",
            "room_id": "r_kit",
            "size_mm": [750.0, 500.0, 820.0],
            "placement": {"mode": "absolute", "position_mm": [7500.0, 3500.0, 0.0]},
        },
    ]
    mep = {
        "circuits": [
            {"id": "S_MIX", "system": "power", "wire_spec": "BV 2.5mm²", "breaker_spec": "C16 30mA", "routing": "floor"},
        ],
        "points": [
            {"id": "p_main", "kind": "panel", "room_id": "r_liv", "position_mm": [300.0, 3500.0], "z_mm": 1700.0},
            # Only 150mm from p_main -> MEP_PANEL_SPACING_TOO_CLOSE
            {"id": "p_weak", "kind": "weak_panel", "room_id": "r_liv", "position_mm": [300.0, 3350.0], "z_mm": 400.0},
            # Buried behind cab_wardrobe (x=2000..3600, y=3350..3950, z=0..2400) -> MEP_POINT_BLOCKED_BY_ITEM
            {"id": "s_blocked", "kind": "socket", "room_id": "r_liv", "position_mm": [2800.0, 3900.0], "z_mm": 300.0, "circuit_id": "S_MIX"},
            # Intentionally recessed inside cabinet -> should NOT be flagged
            {"id": "s_inside_ok", "kind": "socket", "room_id": "r_liv", "position_mm": [2300.0, 3900.0], "z_mm": 300.0, "label": "柜内预留扫地机"},
            # Gas point with socket 120mm away & no smoke alarm
            {"id": "g_kit", "kind": "gas", "room_id": "r_kit", "position_mm": [6000.0, 3900.0], "z_mm": 700.0},
            {"id": "s_near_gas", "kind": "socket", "room_id": "r_kit", "position_mm": [6120.0, 3900.0], "z_mm": 1150.0, "circuit_id": "S_MIX"},
            # Hot/cold pair with 260mm spacing & 25mm height delta, and cold far (>1000mm) from sink_kit
            {"id": "c_far", "kind": "cold", "room_id": "r_kit", "position_mm": [5600.0, 1500.0], "z_mm": 500.0},
            {"id": "h_bad", "kind": "hot", "room_id": "r_kit", "position_mm": [5860.0, 1500.0], "z_mm": 525.0},
        ],
    }
    sp = _make_project(tmp_path, items, mep)
    rep = run_solve_check(sp, write_state=False)
    codes = {i.code for i in rep.issues}
    assert not rep.ok
    assert "MEP_PANEL_SPACING_TOO_CLOSE" in codes
    assert "MEP_POINT_BLOCKED_BY_ITEM" in codes
    assert "MEP_GAS_ELECTRICAL_HAZARD" in codes
    assert "MEP_GAS_MISSING_ALARM" in codes
    assert "MEP_HOT_COLD_SPACING" in codes
    assert "MEP_FIXTURE_PLUMBING_UNPAIRED" in codes
    assert "MEP_CIRCUIT_OVERLOAD" in codes
    blocked_items = [i.items for i in rep.issues if i.code == "MEP_POINT_BLOCKED_BY_ITEM"]
    assert ["s_blocked", "cab_wardrobe"] in blocked_items
    assert not any("s_inside_ok" in pair for pair in blocked_items)


def test_clean_cross_trade_scene_passes(tmp_path: Path) -> None:
    items = [
        {
            "id": "cab_base",
            "name": "厨房地柜",
            "category": "cabinet",
            "room_id": "r_kit",
            "size_mm": [1400.0, 600.0, 850.0],
            "placement": {"mode": "absolute", "position_mm": [6100.0, 3650.0, 0.0], "rot_deg": 180.0},
        },
        {
            "id": "sink_kit",
            "name": "厨房水槽",
            "category": "sanitary",
            "room_id": "r_kit",
            "size_mm": [750.0, 500.0, 820.0],
            "placement": {"mode": "absolute", "position_mm": [7300.0, 3650.0, 0.0], "rot_deg": 180.0},
        },
    ]
    mep = {
        "circuits": [
            {"id": "L1", "system": "light", "wire_spec": "BV 2.5mm²", "breaker_spec": "C16 1P+N", "routing": "ceiling"},
            {"id": "S1", "system": "power", "wire_spec": "BV 2.5mm²", "breaker_spec": "C16 30mA", "routing": "floor"},
            {"id": "K1", "system": "power", "wire_spec": "BV 4mm²", "breaker_spec": "C25 30mA", "routing": "ceiling"},
        ],
        "points": [
            {"id": "p_main", "kind": "panel", "room_id": "r_liv", "position_mm": [300.0, 3500.0], "z_mm": 1700.0},
            {"id": "p_weak", "kind": "weak_panel", "room_id": "r_liv", "position_mm": [300.0, 2900.0], "z_mm": 400.0},
            {"id": "l_liv", "kind": "light", "room_id": "r_liv", "position_mm": [2500.0, 2000.0], "z_mm": 2650.0, "circuit_id": "L1"},
            {"id": "l_kit", "kind": "downlight", "room_id": "r_kit", "position_mm": [6500.0, 2000.0], "z_mm": 2450.0, "circuit_id": "L1"},
            {"id": "sw_liv", "kind": "switch1", "room_id": "r_liv", "position_mm": [1650.0, 260.0], "z_mm": 1300.0, "links": ["l_liv"], "circuit_id": "L1"},
            {"id": "sw_kit", "kind": "switch1", "room_id": "r_liv", "position_mm": [4950.0, 400.0], "z_mm": 1300.0, "links": ["l_kit"], "circuit_id": "L1"},
            {"id": "s1", "kind": "socket", "room_id": "r_liv", "position_mm": [2000.0, 260.0], "z_mm": 300.0, "circuit_id": "S1"},
            {"id": "s2", "kind": "socket", "room_id": "r_liv", "position_mm": [2800.0, 260.0], "z_mm": 300.0, "circuit_id": "S1"},
            {"id": "s3", "kind": "socket", "room_id": "r_liv", "position_mm": [2000.0, 3900.0], "z_mm": 300.0, "circuit_id": "S1"},
            {"id": "s4", "kind": "socket_usb", "room_id": "r_liv", "position_mm": [3200.0, 3900.0], "z_mm": 300.0, "circuit_id": "S1"},
            # Kitchen countertop sockets at z=1150 above 850mm base cabinet -> NOT blocked!
            {"id": "k_hood", "kind": "socket_hood", "room_id": "r_kit", "position_mm": [6000.0, 3900.0], "z_mm": 2150.0, "circuit_id": "K1"},
            {"id": "k1", "kind": "socket", "room_id": "r_kit", "position_mm": [6400.0, 3900.0], "z_mm": 1150.0, "circuit_id": "K1"},
            {"id": "k2", "kind": "socket", "room_id": "r_kit", "position_mm": [6800.0, 3900.0], "z_mm": 1150.0, "circuit_id": "K1"},
            {"id": "k3", "kind": "socket", "room_id": "r_kit", "position_mm": [7600.0, 3900.0], "z_mm": 1150.0, "circuit_id": "K1"},
            {"id": "k4", "kind": "socket", "room_id": "r_kit", "position_mm": [7850.0, 2200.0], "z_mm": 300.0, "circuit_id": "K1"},
            # Gas >= 300mm from all sockets + smoke alarm present
            {"id": "g_kit", "kind": "gas", "room_id": "r_kit", "position_mm": [5600.0, 3900.0], "z_mm": 700.0},
            {"id": "sm_kit", "kind": "smoke", "room_id": "r_kit", "position_mm": [6000.0, 3200.0], "z_mm": 2400.0},
            # Hot/cold paired at 150mm & same height near sink
            {"id": "h_sink", "kind": "hot", "room_id": "r_kit", "position_mm": [7125.0, 3920.0], "z_mm": 500.0},
            {"id": "c_sink", "kind": "cold", "room_id": "r_kit", "position_mm": [7275.0, 3920.0], "z_mm": 500.0},
        ],
    }
    sp = _make_project(tmp_path, items, mep)
    rep = run_solve_check(sp, write_state=False)
    assert rep.ok, f"Unexpected issues: {[i.model_dump() for i in rep.issues]}"
    assert not any(i.code.startswith("MEP_") for i in rep.issues)
