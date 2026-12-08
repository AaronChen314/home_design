"""Tests for Slice 4.1 thin non-CAD ingest preprocessing."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from hd.ingest.prep import parse_aspect, parse_corners, prep_non_cad_input, solve_perspective_coeffs


def test_pure_python_perspective_solver_identity_and_scale() -> None:
    dst = [(0.0, 0.0), (100.0, 0.0), (100.0, 50.0), (0.0, 50.0)]
    src = [(10.0, 20.0), (210.0, 20.0), (210.0, 120.0), (10.0, 120.0)]
    c = solve_perspective_coeffs(dst, src)
    # Test mapping (50, 25) -> (110, 70)
    x, y = 50.0, 25.0
    denom = c[6] * x + c[7] * y + 1.0
    u = (c[0] * x + c[1] * y + c[2]) / denom
    v = (c[3] * x + c[4] * y + c[5]) / denom
    assert abs(u - 110.0) < 1e-6 and abs(v - 70.0) < 1e-6


def test_parse_corners_and_aspect_fail_loud() -> None:
    pts = parse_corners("0,0,100,0,100,80,0,80")
    assert len(pts) == 4 and pts[2] == (100.0, 80.0)
    assert parse_aspect("12000:9000") == (12000.0, 9000.0)
    with pytest.raises(ValueError):
        parse_corners("0,0,100,0")
    with pytest.raises(ValueError):
        parse_aspect("0:100")


def test_prep_non_cad_missing_file_fails_loud(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        prep_non_cad_input(tmp_path / "missing.jpg", tmp_path / "out")


@pytest.mark.skipif(importlib.util.find_spec("PIL") is None, reason="Optional pillow extra not installed")
def test_prep_image_upright_grid_and_four_corner_warp(tmp_path: Path) -> None:
    from PIL import Image  # type: ignore[import-not-found]

    src_img = tmp_path / "photo.png"
    Image.new("RGB", (600, 400), color=(245, 245, 240)).save(src_img)

    out_dir = tmp_path / "ingest_out"
    res = prep_non_cad_input(
        src_img,
        out_dir,
        corners="40,30,560,50,540,370,60,360",
        aspect="12000:8000",
        grade="photo_ref",
    )
    assert res["ok"] is True
    assert Path(str(res["upright_png"])).is_file()
    assert Path(str(res["grid_ref_png"])).is_file()
    assert Path(str(res["warped_png"])).is_file()
    assert res["underlay_meta_template"]["quality_grade"] == "photo_ref"  # type: ignore[index]
