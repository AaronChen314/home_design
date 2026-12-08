"""Thin preprocessing for photos, screenshots, and PDFs (EXIF upright, grid ruler, optional 4-pt warp)."""

from __future__ import annotations

import math
from pathlib import Path

from hd.schema_ext import QualityGrade

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}


def solve_perspective_coeffs(
    dst_pts: list[tuple[float, float]],
    src_pts: list[tuple[float, float]],
) -> tuple[float, float, float, float, float, float, float, float]:
    """Solve 8 perspective transform coefficients mapping dst(x, y) -> src(u, v) using pure Python."""
    if len(dst_pts) != 4 or len(src_pts) != 4:
        raise ValueError("Perspective transform requires exactly 4 source and 4 destination corner points")
    mat: list[list[float]] = []
    for (x, y), (u, v) in zip(dst_pts, src_pts):
        mat.append([x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y, u])
        mat.append([0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y, v])

    n = 8
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(mat[r][col]))
        if abs(mat[piv][col]) < 1e-12:
            raise ValueError("Degenerate corner points: cannot solve perspective transform")
        mat[col], mat[piv] = mat[piv], mat[col]
        div = mat[col][col]
        for j in range(col, n + 1):
            mat[col][j] /= div
        for r in range(n):
            if r == col:
                continue
            factor = mat[r][col]
            for j in range(col, n + 1):
                mat[r][j] -= factor * mat[col][j]
    sol = tuple(float(mat[i][n]) for i in range(n))
    return sol  # type: ignore[return-value]


def parse_corners(raw: str) -> list[tuple[float, float]]:
    """Parse 8 comma-separated pixel coordinates `x1,y1,x2,y2,x3,y3,x4,y4` (TL, TR, BR, BL)."""
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if len(parts) != 8:
        raise ValueError(f"--corners expects 8 numbers (x1,y1,x2,y2,x3,y3,x4,y4), got {len(parts)}")
    vals = [float(p) for p in parts]
    return [(vals[0], vals[1]), (vals[2], vals[3]), (vals[4], vals[5]), (vals[6], vals[7])]


def parse_aspect(raw: str) -> tuple[float, float]:
    """Parse aspect ratio string `W:H` (e.g. `12000:9000` or `4:3`)."""
    sep = ":" if ":" in raw else "x"
    parts = [p.strip() for p in raw.lower().split(sep) if p.strip()]
    if len(parts) != 2:
        raise ValueError(f"--aspect expects 'W:H' (e.g. 12000:9000), got '{raw}'")
    w, h = float(parts[0]), float(parts[1])
    if w <= 0.0 or h <= 0.0:
        raise ValueError(f"--aspect dimensions must be positive, got '{raw}'")
    return w, h


def _require_pil():
    try:
        from PIL import Image, ImageDraw, ImageOps  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ImportError(
            "Pillow is required for `hd ingest`. Install optional ingest deps via: uv sync --extra ingest"
        ) from exc
    return Image, ImageDraw, ImageOps


def _draw_grid_ref(img, out_path: Path) -> Path:
    Image, ImageDraw, _ = _require_pil()
    vis = img.convert("RGB").copy()
    w, h = vis.size
    step = max(100, int(round(max(w, h) / 10.0 / 50.0) * 50))
    draw = ImageDraw.Draw(vis)
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=(220, 70, 70), width=1)
        draw.text((x + 4, 4), f"X={x}", fill=(200, 30, 30))
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=(50, 110, 220), width=1)
        draw.text((4, y + 4), f"Y={y}", fill=(30, 80, 200))
    vis.save(out_path)
    return out_path


def _warp_four_corners(img, corners: list[tuple[float, float]], aspect: str | None) -> object:
    Image, _, _ = _require_pil()
    tl, tr, br, bl = corners
    top_w = math.hypot(tr[0] - tl[0], tr[1] - tl[1])
    bot_w = math.hypot(br[0] - bl[0], br[1] - bl[1])
    left_h = math.hypot(bl[0] - tl[0], bl[1] - tl[1])
    right_h = math.hypot(br[0] - tr[0], br[1] - tr[1])
    out_w = max(200, int(round(max(top_w, bot_w))))
    if aspect:
        aw, ah = parse_aspect(aspect)
        out_h = max(200, int(round(out_w * (ah / aw))))
    else:
        out_h = max(200, int(round(max(left_h, right_h))))
    dst_pts = [(0.0, 0.0), (float(out_w), 0.0), (float(out_w), float(out_h)), (0.0, float(out_h))]
    coeffs = solve_perspective_coeffs(dst_pts, corners)
    return img.transform((out_w, out_h), Image.Transform.PERSPECTIVE, coeffs, resample=Image.Resampling.BICUBIC)


def _load_pdf_page(pdf_path: Path, page_index: int, dpi: int):
    try:
        import fitz  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ImportError(
            "PyMuPDF (`pymupdf`) is required for PDF `hd ingest`. Install via: uv sync --extra ingest"
        ) from exc
    Image, _, _ = _require_pil()
    doc = fitz.open(str(pdf_path))
    if page_index < 0 or page_index >= len(doc):
        raise ValueError(f"PDF page {page_index} out of range (total pages: {len(doc)}) for {pdf_path}")
    pg = doc[page_index]
    has_vectors = len(pg.get_drawings()) >= 20
    pix = pg.get_pixmap(dpi=dpi, alpha=False)
    img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    meta = {"page_count": len(doc), "page_index": page_index, "has_vector_drawings": has_vectors}
    doc.close()
    return img, meta


def prep_non_cad_input(
    input_path: Path,
    out_dir: Path,
    *,
    page: int = 0,
    dpi: int = 200,
    corners: str | None = None,
    aspect: str | None = None,
    grade: QualityGrade = "photo_ref",
) -> dict[str, object]:
    """Normalize a photo, screenshot, or PDF page for AI Harness reading into BaseShell."""
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = input_path.suffix.lower()

    pdf_meta: dict[str, object] | None = None
    if ext == ".pdf":
        img, pdf_meta = _load_pdf_page(input_path, page, dpi)
    elif ext in _IMAGE_EXTS:
        Image, _, ImageOps = _require_pil()
        with Image.open(input_path) as raw:
            img = ImageOps.exif_transpose(raw).convert("RGB")
    else:
        raise ValueError(f"Unsupported non-CAD input format '{ext}' for {input_path} (expected PDF or image)")

    upright_path = out_dir / "upright.png"
    img.save(upright_path)
    grid_path = _draw_grid_ref(img, out_dir / "grid_ref.png")

    warped_path: Path | None = None
    active_path = upright_path
    active_size = list(img.size)
    if corners:
        warped = _warp_four_corners(img, parse_corners(corners), aspect)
        warped_path = out_dir / "warped.png"
        warped.save(warped_path)
        _draw_grid_ref(warped, out_dir / "warped_grid_ref.png")
        active_path = warped_path
        active_size = list(warped.size)

    return {
        "ok": True,
        "source": str(input_path.resolve()),
        "upright_png": str(upright_path.resolve()),
        "grid_ref_png": str(grid_path.resolve()),
        "warped_png": str(warped_path.resolve()) if warped_path else None,
        "image_size_px": active_size,
        "pdf_meta": pdf_meta,
        "underlay_meta_template": {
            "image_path": str(active_path.resolve()),
            "quality_grade": grade,
            "scale_note": "请由多模态 Harness 按图上标注尺寸填写 BaseShell + dim_chains",
        },
    }
