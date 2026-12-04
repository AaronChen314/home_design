"""Shared 1:1 CAD vector extraction, MIF/Unicode decoding, and SVG/PNG renderer."""

from __future__ import annotations

import re
import shutil
import subprocess
from html import escape
from pathlib import Path

import ezdxf
from ezdxf import path as ez_path
from ezdxf.colors import aci2rgb
from ezdxf.entities import DXFEntity
from ezdxf.lldxf.encoding import decode_mif_to_unicode
from ezdxf.lldxf.validator import is_valid_aci_color

CURVE_TYPES = {"LINE", "LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE"}


def decode_cad_text(raw: str) -> str:
    """Decode AutoCAD MIF (\\M+5XXXX) and Unicode (\\U+XXXX) escape sequences."""
    if not raw:
        return ""
    decoded = decode_mif_to_unicode(raw)
    return re.sub(r"\\[Uu]\+([0-9A-Fa-f]{4})", lambda m: chr(int(m.group(1), 16)), decoded)


def build_layer_style_table(doc: ezdxf.document.Drawing) -> dict[str, dict[str, object]]:
    """Build decoded layer style lookup table (clean_name, color, linetype, off)."""
    table: dict[str, dict[str, object]] = {}
    for lay in doc.layers:
        raw_name = lay.dxf.name
        aci = abs(int(lay.color))
        if lay.rgb:
            rgb_hex = "#{:02X}{:02X}{:02X}".format(*lay.rgb)
        elif aci == 7:
            rgb_hex = "#FFFFFF"
        elif is_valid_aci_color(aci):
            r, g, b = aci2rgb(aci)
            rgb_hex = "#{:02X}{:02X}{:02X}".format(r, g, b)
        else:
            rgb_hex = "#E2E8F0"
        ltype = decode_cad_text(str(getattr(lay.dxf, "linetype", "Continuous"))).upper()
        table[raw_name] = {
            "clean_name": decode_cad_text(raw_name),
            "color": rgb_hex,
            "linetype": ltype,
            "off": bool(lay.is_off() or lay.is_frozen()),
        }
    return table


def _resolve_color(
    ent: DXFEntity,
    eff_layer: str,
    parent_color: str | None,
    layer_info: dict[str, dict[str, object]],
) -> str:
    if getattr(ent.dxf, "true_color", None):
        tc = int(ent.dxf.true_color)
        return f"#{(tc >> 16) & 255:02X}{(tc >> 8) & 255:02X}{tc & 255:02X}"
    col = int(getattr(ent.dxf, "color", 256))
    if col == 256:
        return str(layer_info.get(eff_layer, {}).get("color", "#FFFFFF"))
    if col == 0:
        return parent_color or str(layer_info.get(eff_layer, {}).get("color", "#FFFFFF"))
    if col == 7:
        return "#FFFFFF"
    if is_valid_aci_color(abs(col)):
        r, g, b = aci2rgb(abs(col))
        if max(r, g, b) < 55:
            r, g, b = 130, 145, 165
        return f"#{r:02X}{g:02X}{b:02X}"
    return "#E2E8F0"


def _resolve_dash(ent: DXFEntity, eff_layer: str, layer_info: dict[str, dict[str, object]]) -> str:
    lt = str(getattr(ent.dxf, "linetype", "BYLAYER")).upper()
    if lt in {"BYLAYER", "BYBLOCK"}:
        lt = str(layer_info.get(eff_layer, {}).get("linetype", "CONTINUOUS"))
    if any(k in lt for k in ("DASH", "HIDDEN", "DOT", "ISO02", "ISO03")):
        return ' stroke-dasharray="100,70"'
    if any(k in lt for k in ("CENTER", "DOTE", "ISO04", "PHANTOM")):
        return ' stroke-dasharray="240,80,50,80"'
    return ""


def extract_cad_geometry(
    entities: list[DXFEntity],
    doc: ezdxf.document.Drawing,
    layer_info: dict[str, dict[str, object]],
    *,
    offset_xy: tuple[float, float] = (0.0, 0.0),
) -> dict[str, object]:
    """Recursively expand visible CAD entities into hatches, curves, and texts."""
    ox, oy = offset_xy
    hatches: list[tuple[str, list[list[tuple[float, float]]]]] = []
    strokes: list[tuple[str, str, str, list[tuple[float, float]], bool]] = []
    texts: list[tuple[str, str, list[str], float, float, float, float, str]] = []
    stats = {"invisible_filtered": 0, "valid_inserts": 0, "missing_block_inserts": 0, "path_errors": 0}

    def collect(ent: DXFEntity, parent_layer: str = "0", parent_color: str | None = None, depth: int = 0) -> None:
        if int(getattr(ent.dxf, "invisible", 0) or 0) != 0:
            stats["invisible_filtered"] += 1
            return
        raw_lay = str(getattr(ent.dxf, "layer", "0"))
        if layer_info.get(raw_lay, {}).get("off", False):
            return
        eff_lay = raw_lay if (raw_lay != "0" or depth == 0) else parent_layer
        col_hex = _resolve_color(ent, eff_lay, parent_color, layer_info)
        clean_lay = str(layer_info.get(eff_lay, {}).get("clean_name", decode_cad_text(eff_lay)))
        dt = ent.dxftype()

        if dt in {"INSERT", "DIMENSION", "LEADER"} and depth < 6:
            if dt == "INSERT":
                if ent.dxf.name not in doc.blocks:
                    if depth == 0:
                        stats["missing_block_inserts"] += 1
                    return
                if depth == 0:
                    stats["valid_inserts"] += 1
            for child in ent.virtual_entities():
                collect(child, eff_lay, col_hex, depth + 1)
            return

        if dt == "HATCH":
            loops: list[list[tuple[float, float]]] = []
            for p in ez_path.from_hatch(ent):
                pts = [(v.x - ox, v.y - oy) for v in p.flattening(distance=15.0)]
                if len(pts) >= 3:
                    loops.append(pts)
            if loops:
                hatches.append((col_hex, loops))
            return

        if dt == "SOLID":
            pts = [
                (ent.dxf.vtx0.x - ox, ent.dxf.vtx0.y - oy),
                (ent.dxf.vtx1.x - ox, ent.dxf.vtx1.y - oy),
                (ent.dxf.vtx3.x - ox, ent.dxf.vtx3.y - oy),
                (ent.dxf.vtx2.x - ox, ent.dxf.vtx2.y - oy),
            ]
            hatches.append((col_hex, [pts]))
            return

        if dt in CURVE_TYPES:
            try:
                p = ez_path.make_path(ent)
            except (ezdxf.DXFError, ValueError, TypeError):
                stats["path_errors"] += 1
                return
            pts = [(v.x - ox, v.y - oy) for v in p.flattening(distance=12.0)]
            if len(pts) >= 2:
                dash = _resolve_dash(ent, eff_lay, layer_info)
                closed = dt == "CIRCLE" or bool(getattr(ent, "closed", False))
                strokes.append((clean_lay, col_hex, dash, pts, closed))
            return

        if dt in {"TEXT", "MTEXT"}:
            raw_txt = ent.plain_text() if dt == "MTEXT" else str(ent.dxf.text)
            lines = [ln.strip() for ln in decode_cad_text(raw_txt).splitlines() if ln.strip()]
            if not lines:
                return
            ins = ent.dxf.insert
            h = float(getattr(ent.dxf, "char_height", getattr(ent.dxf, "height", 150.0)) or 150.0)
            rot = float(ent.get_rotation()) if (dt == "MTEXT" and hasattr(ent, "get_rotation")) else float(getattr(ent.dxf, "rotation", 0.0) or 0.0)
            anchor = "middle" if dt == "MTEXT" and getattr(ent.dxf, "attachment_point", 1) in (2, 5, 8) else "start"
            texts.append((clean_lay, col_hex, lines, ins.x - ox, ins.y - oy, max(80.0, h), rot, anchor))

    for ent in entities:
        collect(ent)
    return {"hatches": hatches, "strokes": strokes, "texts": texts, **stats}


def compute_visible_entity_bbox(
    ent: DXFEntity,
    doc: ezdxf.document.Drawing,
    layer_info: dict[str, dict[str, object]],
) -> tuple[float, float, float, float] | None:
    """Compute visible 2D bounding box of a single entity (expanding INSERTs safely)."""
    geom = extract_cad_geometry([ent], doc, layer_info)
    xs: list[float] = []
    ys: list[float] = []
    for _, loops in geom["hatches"]:  # type: ignore[attr-defined]
        for pts in loops:
            xs.extend(p[0] for p in pts)
            ys.extend(p[1] for p in pts)
    for _, _, _, pts, _ in geom["strokes"]:  # type: ignore[attr-defined]
        xs.extend(p[0] for p in pts)
        ys.extend(p[1] for p in pts)
    if not xs or not ys:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


def rasterize_svg_to_png(svg_path: Path, width_px: int = 2200) -> Path | None:
    """Rasterize `svg_path` to sibling `.png` via rsvg-convert if installed."""
    rsvg = shutil.which("rsvg-convert")
    if not rsvg:
        return None
    png_path = svg_path.with_suffix(".png")
    proc = subprocess.run([rsvg, "-w", str(width_px), "-o", str(png_path), str(svg_path)], capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"rsvg-convert failed on {svg_path}: {proc.stderr.strip()}")
    return png_path


def render_cad_svg(
    geom: dict[str, object],
    out_svg: Path,
    *,
    overlays: list[tuple[float, float, str]] | None = None,
    bounds_override: tuple[float, float, float, float] | None = None,
    png_width: int = 2200,
) -> tuple[Path, Path | None]:
    """Render extracted CAD geometry onto dark-background SVG and optional PNG."""
    out_svg.parent.mkdir(parents=True, exist_ok=True)
    hatches = geom["hatches"]  # type: ignore[assignment]
    strokes = geom["strokes"]  # type: ignore[assignment]
    texts = geom["texts"]  # type: ignore[assignment]

    if bounds_override is not None:
        min_x, min_y, max_x, max_y = bounds_override
    else:
        xs = [p[0] for _, loops in hatches for pts in loops for p in pts] + [p[0] for _, _, _, pts, _ in strokes for p in pts] + [t[3] for t in texts]
        ys = [p[1] for _, loops in hatches for pts in loops for p in pts] + [p[1] for _, _, _, pts, _ in strokes for p in pts] + [t[4] for t in texts]
        min_x, max_x = (min(xs), max(xs)) if xs else (0.0, 1000.0)
        min_y, max_y = (min(ys), max(ys)) if ys else (0.0, 1000.0)

    pad = 600.0
    vb_w = max(1000.0, max_x - min_x + 2 * pad)
    vb_h = max(1000.0, max_y - min_y + 2 * pad)
    sx = lambda x: x - min_x + pad  # noqa: E731
    sy = lambda y: max_y - y + pad  # noqa: E731

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {vb_w:.1f} {vb_h:.1f}" '
        f'width="{png_width}" height="{max(600, int(png_width * vb_h / vb_w))}" '
        'font-family="PingFang SC,Heiti SC,Microsoft YaHei,sans-serif">',
        f'<rect x="0" y="0" width="{vb_w:.1f}" height="{vb_h:.1f}" fill="#0B0F17"/>',
    ]
    for fill_hex, loops in hatches:
        d_str = " ".join("M " + " L ".join(f"{sx(px):.1f} {sy(py):.1f}" for px, py in pts) + " Z" for pts in loops)
        out.append(f'<path d="{d_str}" fill="{fill_hex}" fill-opacity="0.55" fill-rule="evenodd" stroke="none"/>')

    by_lay: dict[str, list[str]] = {}
    for lay, col_hex, dash, pts, closed in strokes:
        p_str = " ".join(f"{sx(px):.1f},{sy(py):.1f}" for px, py in pts)
        tag = "polygon" if closed else "polyline"
        sw = 18.0 if ("墙体" in lay or "WALL" in lay.upper()) else 11.0
        by_lay.setdefault(lay, []).append(f'<{tag} points="{p_str}" fill="none" stroke="{col_hex}" stroke-width="{sw}" stroke-linejoin="round"{dash}/>')
    for idx, (lay, elems) in enumerate(sorted(by_lay.items()), start=1):
        out.append(f'<g id="L{idx:02d}" data-layer="{escape(lay)}">')
        out.extend(elems)
        out.append("</g>")

    out.append('<g data-role="annotations">')
    for _, col_hex, lines, tx, ty, h, rot, anchor in texts:
        r = rot % 360.0
        if 95.0 < r < 265.0:
            r -= 180.0
        tf = f'translate({sx(tx):.1f},{sy(ty):.1f}) rotate({-r:.1f})' if abs(r) > 0.5 else f'translate({sx(tx):.1f},{sy(ty):.1f})'
        if len(lines) == 1:
            out.append(f'<text x="0" y="{h*0.35:.1f}" fill="{col_hex}" font-size="{h:.1f}" text-anchor="{anchor}" transform="{tf}">{escape(lines[0])}</text>')
        else:
            tspans = "".join(f'<tspan x="0" dy="{0 if i==0 else h*1.25:.1f}">{escape(ln)}</tspan>' for i, ln in enumerate(lines))
            out.append(f'<text x="0" y="0" fill="{col_hex}" font-size="{h:.1f}" text-anchor="{anchor}" transform="{tf}">{tspans}</text>')
    out.append("</g>")

    if overlays:
        out.append('<g data-role="candidate-ids">')
        for ox, oy, label in overlays:
            out.append(f'<text x="{sx(ox):.1f}" y="{sy(oy):.1f}" fill="#FACC15" font-size="160" font-weight="bold" text-anchor="middle">{escape(label)}</text>')
        out.append("</g>")
    out.append("</svg>")
    out_svg.write_text("\n".join(out), encoding="utf-8")
    return out_svg, rasterize_svg_to_png(out_svg, width_px=png_width)
