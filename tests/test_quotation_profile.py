"""Tests for decoupled QuoteProfile, external rate cards, and universal takeoff fixes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hd.cli import main
from hd.quotation.takeoff import compute_hardscape_and_material_takeoff
from hd.spatial.solver import load_scene, solve_scene

REPO_ROOT = Path(__file__).resolve().parent.parent
PROJECT_01_STATE = REPO_ROOT / "projects" / "project_01" / "variants" / "v1_default" / "state.json"
SKILL_RATES_SH = REPO_ROOT / "skills" / "project-quotation" / "presets" / "rate_cards" / "shanghai_2026.json"
SKILL_PROFILE_TPL = REPO_ROOT / "skills" / "project-quotation" / "templates" / "quote_profile.template.json"


def test_l_and_arc_shower_unfolding_and_skirting_waste_on_project_01() -> None:
    scene = solve_scene(load_scene(PROJECT_01_STATE))
    lines = compute_hardscape_and_material_takeoff(scene)
    shower_by_room = {ln.room_id: ln.quantity for ln in lines if ln.rate_key == "mm_shower_enclosure"}
    # Master bath is 1-line straight screen (~1.80*2.10=3.78); pub/se baths are arc/L (~(0.93+0.90)*2.10 >= 3.8)
    assert shower_by_room["r_bath_master"] == pytest.approx(3.78, abs=0.05)
    assert shower_by_room["r_bath_pub"] > 3.70
    assert shower_by_room["r_bath_se"] > 3.70
    assert sum(shower_by_room.values()) == pytest.approx(11.46, abs=0.2)

    skirting_tot = sum(ln.quantity for ln in lines if ln.rate_key == "mm_skirting")
    assert skirting_tot == pytest.approx(66.6, abs=1.0)


def test_decoupled_profile_and_external_rate_card_cli(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert SKILL_RATES_SH.is_file()
    assert SKILL_PROFILE_TPL.is_file()
    prof_data = json.loads(SKILL_PROFILE_TPL.read_text(encoding="utf-8"))
    prof_data["profile_name"] = "test_painted_wood_renovation"
    prof_data["scope_switches"]["house_condition"] = "second_hand_renovation"
    prof_data["scope_switches"]["exterior_window_mode"] = "partial"
    prof_data["craft_factors"]["include_window_casings"] = True
    prof_data["craft_factors"]["include_gypsum_moulding"] = True
    prof_data["millwork_pricing"]["paradigm"] = "unfolded_carcass_plus_door"
    prof_data["millwork_pricing"]["reclassify_as_wall_panel_ids"] = ["cab_living_south_w", "cab_living_south_e"]
    prof_data["millwork_pricing"]["suppress_stone_top_ids"] = ["cab_pet_w", "cab_pet_e"]
    prof_data["commercial_terms"]["region"] = "杭州测试"
    prof_path = tmp_path / "quote_profile.json"
    prof_path.write_text(json.dumps(prof_data, ensure_ascii=False, indent=2), encoding="utf-8")

    rates_data = json.loads(SKILL_RATES_SH.read_text(encoding="utf-8"))
    rates_data["meta"]["region"] = "杭州测试"
    rates_path = tmp_path / "rates_hz.json"
    rates_path.write_text(json.dumps(rates_data, ensure_ascii=False), encoding="utf-8")

    out_dir = tmp_path / "quote_v2"
    rc = main(["quote", str(PROJECT_01_STATE), "--profile", str(prof_path), "--rates", str(rates_path), "-o", str(out_dir)])
    out_text = capsys.readouterr().out.strip()
    assert rc == 0
    assert len(out_text.splitlines()) < 25
    summary = json.loads(out_text)
    assert summary["ok"] is True
    assert summary["city"] == "杭州测试"
    assert summary["profile"] == "test_painted_wood_renovation"

    q_json = json.loads((out_dir / "quotation_shanghai.json").read_text(encoding="utf-8"))
    rate_keys = {ln["rate_key"] for ln in q_json["lines"]}
    assert "hs_gut_demolition" in rate_keys
    assert "hs_wall_latex_base" in rate_keys
    assert "mm_exterior_window" in rate_keys
    assert "mm_archway_casing" in rate_keys
    assert "mm_window_casing" in rate_keys
    assert "mm_gypsum_moulding" in rate_keys
    assert "mm_floor_drain" in rate_keys
    assert "mw_carcass_unfolded" in rate_keys
    assert "mw_door_projection" in rate_keys
    assert "mw_kitchen_lower_lin" in rate_keys
    assert q_json["scope_notes"]["included"]
    assert q_json["scope_notes"]["excluded"]
