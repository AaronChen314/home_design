"""Saboteur benchmark: inject 9 single-defect Chinese GB MEP violations into a clean flat and assert 100% detection."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Callable

import pytest

from hd.spatial.validator import run_solve_check


def _clean_base_and_state() -> tuple[dict[str, object], dict[str, object]]:
    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "project_name": "SaboteurGBFlat",
        "outer_boundary": [[0.0, 0.0], [11200.0, 0.0], [11200.0, 4200.0], [0.0, 4200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [11100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_e", "start": [11100.0, 100.0], "end": [11100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [11100.0, 4100.0], "end": [100.0, 4100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 4100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_k", "start": [5100.0, 100.0], "end": [5100.0, 4100.0], "thickness_mm": 120.0, "load_bearing": False},
            {"id": "w_b", "start": [8100.0, 100.0], "end": [8100.0, 4100.0], "thickness_mm": 120.0, "load_bearing": False},
        ],
        "openings": [
            {"id": "d_entry", "kind": "door", "wall_id": "w_s", "offset_mm": 400.0, "width_mm": 900.0, "height_mm": 2100.0, "swing": "in_left"},
            {"id": "d_kit", "kind": "door", "wall_id": "w_k", "offset_mm": 500.0, "width_mm": 800.0, "height_mm": 2100.0, "swing": "in_left"},
            {"id": "d_bath", "kind": "door", "wall_id": "w_b", "offset_mm": 500.0, "width_mm": 800.0, "height_mm": 2100.0, "swing": "in_left"},
        ],
        "fixed_obstacles": [],
        "rooms": [
            {"id": "r_liv", "name": "客厅", "polygon": [[200.0, 200.0], [5040.0, 200.0], [5040.0, 4000.0], [200.0, 4000.0]]},
            {"id": "r_kit", "name": "厨房", "polygon": [[5160.0, 200.0], [8040.0, 200.0], [8040.0, 4000.0], [5160.0, 4000.0]]},
            {"id": "r_bath", "name": "主卫", "polygon": [[8160.0, 200.0], [11000.0, 200.0], [11000.0, 4000.0], [8160.0, 4000.0]]},
        ],
    }
    state = {
        "schema_version": "1.0",
        "variant_id": "v_saboteur",
        "base_shell_path": "../../base/base_shell.json",
        "items": [
            {
                "id": "cab_liv",
                "name": "客厅收纳高柜",
                "category": "wardrobe",
                "room_id": "r_liv",
                "size_mm": [1400.0, 500.0, 2480.0],
                "placement": {"mode": "absolute", "position_mm": [2600.0, 3700.0, 0.0], "rot_deg": 180.0},
            },
            {
                "id": "sink_kit",
                "name": "厨房水槽",
                "category": "sanitary",
                "room_id": "r_kit",
                "size_mm": [750.0, 500.0, 820.0],
                "placement": {"mode": "absolute", "position_mm": [7300.0, 3650.0, 0.0], "rot_deg": 180.0},
            },
            {
                "id": "wc_bath",
                "name": "智能马桶",
                "category": "sanitary",
                "room_id": "r_bath",
                "size_mm": [400.0, 680.0, 740.0],
                "placement": {"mode": "absolute", "position_mm": [10400.0, 2600.0, 0.0], "rot_deg": 90.0},
            },
        ],
        "mep": {
            "circuits": [
                {"id": "L1", "system": "light", "wire_spec": "BV 2.5mm²", "breaker_spec": "C16 1P+N", "routing": "ceiling"},
                {"id": "S1", "system": "power", "wire_spec": "BV 2.5mm²", "breaker_spec": "C16 30mA", "routing": "floor"},
                {"id": "K1", "system": "power", "wire_spec": "BV 4mm²", "breaker_spec": "C25 30mA", "routing": "ceiling"},
                {"id": "B1", "system": "power", "wire_spec": "BV 4mm²", "breaker_spec": "C20 30mA", "routing": "ceiling"},
            ],
            "points": [
                {"id": "p_main", "kind": "panel", "room_id": "r_liv", "position_mm": [300.0, 3500.0], "z_mm": 1700.0},
                {"id": "p_weak", "kind": "weak_panel", "room_id": "r_liv", "position_mm": [300.0, 2900.0], "z_mm": 400.0},
                {"id": "l_liv", "kind": "light", "room_id": "r_liv", "position_mm": [2600.0, 2000.0], "z_mm": 2650.0, "circuit_id": "L1"},
                {"id": "l_kit", "kind": "downlight", "room_id": "r_kit", "position_mm": [6600.0, 2000.0], "z_mm": 2450.0, "circuit_id": "L1"},
                {"id": "l_bath", "kind": "downlight", "room_id": "r_bath", "position_mm": [9500.0, 2000.0], "z_mm": 2450.0, "circuit_id": "L1"},
                {"id": "sw_liv", "kind": "switch1", "room_id": "r_liv", "position_mm": [1650.0, 260.0], "z_mm": 1300.0, "links": ["l_liv"], "circuit_id": "L1"},
                {"id": "sw_kit", "kind": "switch1", "room_id": "r_liv", "position_mm": [4950.0, 400.0], "z_mm": 1300.0, "links": ["l_kit"], "circuit_id": "L1"},
                {"id": "sw_bath", "kind": "switch1", "room_id": "r_kit", "position_mm": [7950.0, 400.0], "z_mm": 1300.0, "links": ["l_bath"], "circuit_id": "L1"},
                {"id": "s1", "kind": "socket", "room_id": "r_liv", "position_mm": [2000.0, 260.0], "z_mm": 300.0, "circuit_id": "S1"},
                {"id": "s2", "kind": "socket", "room_id": "r_liv", "position_mm": [2800.0, 260.0], "z_mm": 300.0, "circuit_id": "S1"},
                {"id": "s3", "kind": "socket", "room_id": "r_liv", "position_mm": [3600.0, 260.0], "z_mm": 300.0, "circuit_id": "S1"},
                {"id": "s4", "kind": "socket_usb", "room_id": "r_liv", "position_mm": [4200.0, 3900.0], "z_mm": 300.0, "circuit_id": "S1"},
                {"id": "k_hood", "kind": "socket_hood", "room_id": "r_kit", "position_mm": [6000.0, 3900.0], "z_mm": 2150.0, "circuit_id": "K1"},
                {"id": "k1", "kind": "socket", "room_id": "r_kit", "position_mm": [6400.0, 3900.0], "z_mm": 1150.0, "circuit_id": "K1"},
                {"id": "k2", "kind": "socket", "room_id": "r_kit", "position_mm": [6800.0, 3900.0], "z_mm": 1150.0, "circuit_id": "K1"},
                {"id": "k3", "kind": "socket", "room_id": "r_kit", "position_mm": [7650.0, 3900.0], "z_mm": 1150.0, "circuit_id": "K1"},
                {"id": "k4", "kind": "socket", "room_id": "r_kit", "position_mm": [7900.0, 2200.0], "z_mm": 300.0, "circuit_id": "K1"},
                {"id": "g_kit", "kind": "gas", "room_id": "r_kit", "position_mm": [5600.0, 3900.0], "z_mm": 700.0},
                {"id": "sm_kit", "kind": "smoke", "room_id": "r_kit", "position_mm": [6200.0, 3000.0], "z_mm": 2400.0},
                {"id": "h_sink", "kind": "hot", "room_id": "r_kit", "position_mm": [7225.0, 3920.0], "z_mm": 500.0},
                {"id": "c_sink", "kind": "cold", "room_id": "r_kit", "position_mm": [7375.0, 3920.0], "z_mm": 500.0},
                {"id": "sb1", "kind": "socket_wp", "room_id": "r_bath", "position_mm": [9000.0, 3900.0], "z_mm": 1300.0, "circuit_id": "B1"},
                {"id": "c_wc", "kind": "cold", "room_id": "r_bath", "position_mm": [10850.0, 2600.0], "z_mm": 250.0},
            ],
        },
    }
    return base, state


def _run_case(tmp_path: Path, state: dict[str, object], base: dict[str, object]) -> list[object]:
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v_saboteur"
    base_dir.mkdir(parents=True, exist_ok=True)
    var_dir.mkdir(parents=True, exist_ok=True)
    (base_dir / "base_shell.json").write_text(json.dumps(base), encoding="utf-8")
    sp = var_dir / "state.json"
    sp.write_text(json.dumps(state), encoding="utf-8")
    return run_solve_check(sp, write_state=False).issues


def _sabotage_panel_too_close(st: dict[str, object]) -> None:
    pts: list[dict[str, object]] = st["mep"]["points"]  # type: ignore[index]
    next(p for p in pts if p["id"] == "p_weak")["position_mm"] = [300.0, 3350.0]


def _sabotage_gas_socket(st: dict[str, object]) -> None:
    pts: list[dict[str, object]] = st["mep"]["points"]  # type: ignore[index]
    pts.append({"id": "k_hazard", "kind": "socket", "room_id": "r_kit", "position_mm": [5720.0, 3900.0], "z_mm": 1150.0, "circuit_id": "K1"})


def _sabotage_missing_gas_alarm(st: dict[str, object]) -> None:
    st["mep"]["points"] = [p for p in st["mep"]["points"] if p["id"] != "sm_kit"]  # type: ignore[index]


def _sabotage_socket_blocked_by_wardrobe(st: dict[str, object]) -> None:
    pts: list[dict[str, object]] = st["mep"]["points"]  # type: ignore[index]
    pts.append({"id": "s_buried", "kind": "socket", "room_id": "r_liv", "position_mm": [2600.0, 3900.0], "z_mm": 300.0, "circuit_id": "S1"})


def _sabotage_switch_behind_door(st: dict[str, object]) -> None:
    pts: list[dict[str, object]] = st["mep"]["points"]  # type: ignore[index]
    next(p for p in pts if p["id"] == "sw_liv")["position_mm"] = [700.0, 450.0]


def _sabotage_bath_non_wp_socket(st: dict[str, object]) -> None:
    pts: list[dict[str, object]] = st["mep"]["points"]  # type: ignore[index]
    next(p for p in pts if p["id"] == "sb1")["kind"] = "socket"


def _sabotage_hot_cold_spacing(st: dict[str, object]) -> None:
    pts: list[dict[str, object]] = st["mep"]["points"]  # type: ignore[index]
    next(p for p in pts if p["id"] == "c_sink")["position_mm"] = [7525.0, 3920.0]


def _sabotage_plumbing_too_far(st: dict[str, object]) -> None:
    pts: list[dict[str, object]] = st["mep"]["points"]  # type: ignore[index]
    next(p for p in pts if p["id"] == "c_wc")["position_mm"] = [8400.0, 400.0]


def _sabotage_lighting_circuit_overload(st: dict[str, object]) -> None:
    pts: list[dict[str, object]] = st["mep"]["points"]  # type: ignore[index]
    sw = next(p for p in pts if p["id"] == "sw_liv")
    for idx in range(15):
        lid = f"dl_extra_{idx}"
        pts.append({"id": lid, "kind": "downlight", "room_id": "r_liv", "position_mm": [1000.0 + idx * 200.0, 1500.0], "z_mm": 2650.0, "circuit_id": "L1"})
        sw["links"].append(lid)  # type: ignore[union-attr]


def test_saboteur_baseline_is_100pct_clean(tmp_path: Path) -> None:
    base, state = _clean_base_and_state()
    issues = _run_case(tmp_path, state, base)
    assert not issues, f"Baseline should be clean, got: {issues}"


@pytest.mark.parametrize(
    ("name", "mutator", "expected_code", "expected_priority"),
    [
        ("panel_spacing_150mm", _sabotage_panel_too_close, "MEP_PANEL_SPACING_TOO_CLOSE", "[L1"),
        ("gas_socket_120mm", _sabotage_gas_socket, "MEP_GAS_ELECTRICAL_HAZARD", "[L1"),
        ("missing_gas_alarm", _sabotage_missing_gas_alarm, "MEP_GAS_MISSING_ALARM", "[L1"),
        ("socket_behind_wardrobe", _sabotage_socket_blocked_by_wardrobe, "MEP_POINT_BLOCKED_BY_ITEM", "[L3"),
        ("switch_behind_door", _sabotage_switch_behind_door, "MEP_SWITCH_BEHIND_DOOR", None),
        ("bath_non_wp_socket", _sabotage_bath_non_wp_socket, "MEP_BATH_NON_WATERPROOF_SOCKET", None),
        ("hot_cold_300mm", _sabotage_hot_cold_spacing, "MEP_HOT_COLD_SPACING", "[L2"),
        ("wc_cold_2m_away", _sabotage_plumbing_too_far, "MEP_FIXTURE_PLUMBING_UNPAIRED", "[L2"),
        ("lighting_18_points", _sabotage_lighting_circuit_overload, "MEP_CIRCUIT_OVERLOAD", "[L1"),
    ],
)
def test_saboteur_defect_caught(
    tmp_path: Path,
    name: str,
    mutator: Callable[[dict[str, object]], None],
    expected_code: str,
    expected_priority: str | None,
) -> None:
    base, state = _clean_base_and_state()
    mutated = copy.deepcopy(state)
    mutator(mutated)
    issues = _run_case(tmp_path / name, mutated, base)
    matched = [i for i in issues if i.code == expected_code]
    assert matched, f"Saboteur '{name}' missed expected {expected_code}; got {[i.code for i in issues]}"
    if expected_priority is not None:
        assert any(expected_priority in sug for sug in matched[0].fix_suggestions)
