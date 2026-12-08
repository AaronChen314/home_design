"""Tests for Slice 5.2 bundle uncertainty checklist aggregation and interactive overlay slider."""

from __future__ import annotations

import json
from pathlib import Path

from hd.exporters.to_bundle import export_project_bundle, verify_bundle_integrity

_TINY_PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
    b"\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82"
)


def test_bundle_renders_uncertainty_checklist_and_overlay_slider(tmp_path: Path) -> None:
    inp_dir = tmp_path / "inputs"
    base_dir = tmp_path / "base"
    var_dir = tmp_path / "variants" / "v1"
    for d in (inp_dir, base_dir, var_dir):
        d.mkdir(parents=True)
    raw_photo = inp_dir / "phone_photo.png"
    raw_photo.write_bytes(_TINY_PNG)

    base = {
        "schema_version": "1.0",
        "unit": "mm",
        "project_name": "PhotoProject",
        "outer_boundary": [[0.0, 0.0], [4200.0, 0.0], [4200.0, 3200.0], [0.0, 3200.0]],
        "walls": [
            {"id": "w_s", "start": [100.0, 100.0], "end": [4100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True, "bearing_source": "inferred"},
            {"id": "w_e", "start": [4100.0, 100.0], "end": [4100.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_n", "start": [4100.0, 3100.0], "end": [100.0, 3100.0], "thickness_mm": 200.0, "load_bearing": True},
            {"id": "w_w", "start": [100.0, 3100.0], "end": [100.0, 100.0], "thickness_mm": 200.0, "load_bearing": True},
        ],
        "openings": [
            {"id": "win_n", "kind": "window", "wall_id": "w_n", "offset_mm": 1000.0, "width_mm": 1800.0, "height_mm": 1500.0, "sill_mm": 900.0, "unsure": True},
        ],
        "fixed_obstacles": [],
        "rooms": [{"id": "r1", "name": "客厅", "polygon": [[200.0, 200.0], [4000.0, 200.0], [4000.0, 3000.0], [200.0, 3000.0]]}],
        "underlay_meta": {"image_path": "inputs/phone_photo.png", "quality_grade": "estimated_scale", "scale_note": "按入户门900mm估算"},
        "uncertainties": [{"id": "u1", "category": "height", "message": "现场净层高待激光测距复核", "assumption": "2800mm"}],
    }
    (base_dir / "base_shell.json").write_text(json.dumps(base, ensure_ascii=False), encoding="utf-8")
    sp = var_dir / "state.json"
    sp.write_text(
        json.dumps({"schema_version": "1.0", "variant_id": "v1", "base_shell_path": "../../base/base_shell.json", "items": []}),
        encoding="utf-8",
    )

    res = export_project_bundle(sp)
    assert res["ok"] is True
    assert int(res["uncertainty_count"]) >= 4  # scale + u1 + inferred wall + unsure window

    bundle_dir = Path(str(res["bundle_dir"]))
    html_txt = (bundle_dir / "全屋成果交互画册.html").read_text(encoding="utf-8")
    md_txt = (bundle_dir / "交付成果总览.md").read_text(encoding="utf-8")

    assert "待确认清单" in html_txt and "待确认清单" in md_txt
    assert "按入户门900mm估算" in html_txt
    assert "w_s" in html_txt and "win_n" in html_txt
    assert 'id="overlay-slider"' in html_txt
    assert (bundle_dir / "02_CAD平面与叠图校验" / "00_原始底图参考.png").is_file()

    integrity = verify_bundle_integrity(bundle_dir, strict=True)
    assert integrity["ok"] is True and integrity["broken_links"] == []
