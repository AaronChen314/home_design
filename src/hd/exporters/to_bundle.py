"""Project-agnostic deliverable bundler and zero-broken-link verifier."""

from __future__ import annotations

import html
import json
import os
import re
import shutil
import stat
from pathlib import Path
from urllib.parse import unquote

from shapely.geometry import Polygon

from hd.dwg.millwork_elevation_svg import render_millwork_elevations
from hd.dwg.svg_renderer import render_layout_2d_svg
from hd.exporters.to_bom import export_bom
from hd.exporters.to_dwg import export_layered_dxf
from hd.exporters.to_skp import export_skp_bridge
from hd.millwork.studio_runner import find_project_textures_dir
from hd.spatial.solver import ResolvedScene, load_scene, solve_scene
from hd.spatial.validator import validate_scene

_SKIP_PREFIXES = ("http://", "https://", "mailto:", "tel:", "data:", "javascript:", "#")
_ATTR_REF_RE = re.compile(r'\b(?:src|href)\s*=\s*["\']([^"\']+)["\']', re.IGNORECASE)
_JSON_REL_RE = re.compile(r'["\'](\./[^"\'$<>\s]+?\.[A-Za-z0-9]{2,8})["\']')
_MD_LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
_RENDER_PREFIXES = ("renders_pbr", "renders_cycles", "renders_clay", "renders_cutaway", "renders_both", "review_clay")
_IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
_MANAGED_DIRS = ("01_空间渲染与白模", "02_CAD平面与叠图校验", "03_全屋定制立面展开图", "04_3D模型与SketchUp导入", "05_面积与报价清单BOM")


def _extract_doc_refs(doc_path: Path) -> list[str]:
    text = doc_path.read_text(encoding="utf-8")
    raw = (
        _ATTR_REF_RE.findall(text) + _JSON_REL_RE.findall(text)
        if doc_path.suffix.lower() == ".html"
        else [m.strip().split(' "', 1)[0].strip("<>") for m in _MD_LINK_RE.findall(text)] + _ATTR_REF_RE.findall(text)
    )
    return [
        s for s in (i.strip() for i in dict.fromkeys(raw))
        if s and not s.lower().startswith(_SKIP_PREFIXES) and "${" not in s and unquote(s.split("#", 1)[0].split("?", 1)[0]).strip()
    ]


def verify_bundle_integrity(bundle_dir: Path, *, strict: bool = False) -> dict[str, object]:
    """Verify every relative link/image in `.html` and `.md` files inside `bundle_dir` exists and is non-empty."""
    bundle_dir = bundle_dir.resolve()
    if not bundle_dir.is_dir():
        raise FileNotFoundError(f"Bundle directory not found: {bundle_dir}")
    all_files = sorted(p for p in bundle_dir.rglob("*") if p.is_file())
    doc_files = [p for p in all_files if p.suffix.lower() in {".html", ".md"}]
    broken: list[dict[str, str]] = []
    checked_refs = 0
    for doc in doc_files:
        rel_doc = doc.relative_to(bundle_dir).as_posix()
        for raw_ref in _extract_doc_refs(doc):
            checked_refs += 1
            target = (doc.parent / unquote(raw_ref.split("#", 1)[0].split("?", 1)[0]).strip()).resolve()
            reason = "missing" if not target.exists() else ("not_a_file" if not target.is_file() else ("empty_file" if target.stat().st_size <= 0 else ""))
            if reason:
                broken.append({"source": rel_doc, "ref": raw_ref, "reason": reason})
    if strict and broken:
        preview = "; ".join(f"{b['source']} -> {b['ref']} ({b['reason']})" for b in broken[:5])
        raise RuntimeError(f"Bundle integrity check failed ({len(broken)} broken link(s)): {preview}")
    return {"ok": len(broken) == 0, "checked_refs": checked_refs, "broken_links": broken, "file_count": len(all_files), "doc_count": len(doc_files)}


def _copy_nonempty(src: Path, dst: Path) -> str | None:
    if not src.is_file() or src.stat().st_size <= 0:
        return None
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return dst.name


def _stage_models_and_skp(scene: ResolvedScene, variant_dir: Path, exports_dir: Path, dst_dir: Path) -> tuple[Path, Path]:
    dst_dir.mkdir(parents=True, exist_ok=True)
    vid = scene.variant.variant_id
    daes = sorted(p for p in exports_dir.glob("*.dae") if p.is_file() and p.stat().st_size > 0)
    if not daes:
        export_skp_bridge(scene, exports_dir, prefer_blender=False, open_skp=False)
        daes = sorted(p for p in exports_dir.glob("*.dae") if p.is_file() and p.stat().st_size > 0)
    pref_dae = exports_dir / f"{vid}_model.dae"
    dae_src = pref_dae if (pref_dae.is_file() and pref_dae.stat().st_size > 0) else daes[0]
    dae_name, skp_name = dae_src.name, f"{dae_src.stem}.skp"

    for fp in sorted(p for ext in ("*.dae", "*.glb", "*.blend") for p in exports_dir.glob(ext)):
        _copy_nonempty(fp, dst_dir / fp.name)
    if not (dst_dir / "scene.blend").exists():
        _copy_nonempty(variant_dir / "scene.blend", dst_dir / "scene.blend")

    tex_src = (exports_dir / "textures") if (exports_dir / "textures").is_dir() else find_project_textures_dir(scene.state_path)
    if tex_src is not None and tex_src.is_dir():
        for tf in sorted(tex_src.rglob("*")):
            _copy_nonempty(tf, dst_dir / "textures" / tf.relative_to(tex_src))

    rb_src = exports_dir / "import_to_skp.rb"
    if rb_src.is_file() and rb_src.stat().st_size > 0:
        rb_txt = rb_src.read_text(encoding="utf-8")
        rb_txt = re.sub(r'dae_file\s*=\s*(?:"[^"]*"|\'[^\']*\'|File\.expand_path\([^\n]+\))', f'dae_file = File.expand_path("{dae_name}", __dir__)', rb_txt)
        rb_txt = re.sub(r'model\.save\((?:"[^"]*"|\'[^\']*\'|File\.expand_path\([^\n]+\))\)', f'model.save(File.expand_path("{skp_name}", __dir__))', rb_txt)
        if "File.expand_path(" not in rb_txt:
            rb_txt = f'dae_file = File.expand_path("{dae_name}", __dir__)\n' + rb_txt
    else:
        rb_txt = f'dae_file = File.expand_path("{dae_name}", __dir__)\nSketchup.active_model.import(dae_file, false)\nSketchup.active_model.save(File.expand_path("{skp_name}", __dir__))\n'
    rb_dst = dst_dir / "import_to_skp.rb"
    rb_dst.write_text(rb_txt, encoding="utf-8")

    cmd_path = dst_dir / "一键用SketchUp打开.command"
    apps = '"/Applications/SketchUp 2026/SketchUp.app" "/Applications/SketchUp 2025/SketchUp.app" "/Applications/SketchUp 2024/SketchUp.app" "/Applications/SketchUp 2023/SketchUp.app" "$HOME/Applications/SketchUp 2026/SketchUp.app" "$HOME/Applications/SketchUp 2025/SketchUp.app"'
    cmd_path.write_text(
        f'#!/bin/zsh\nset -e\nDIR="$(cd "$(dirname "$0")" && pwd)"\nRB_FILE="$DIR/import_to_skp.rb"\n'
        f'for APP in {apps}; do\n  if [ -d "$APP" ]; then\n    open -n -a "$APP" --args -RubyStartup "$RB_FILE"\n    exit 0\n  fi\ndone\n'
        f'echo "未检测到 SketchUp.app，请手动打开 SketchUp 导入同目录下的 {dae_name}"\n',
        encoding="utf-8",
    )
    os.chmod(cmd_path, os.stat(cmd_path).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return rb_dst, cmd_path


def _collect_renders(variant_dir: Path, bundle_dir: Path) -> list[dict[str, str]]:
    renders: list[dict[str, str]] = []
    for sub in sorted(p for p in variant_dir.iterdir() if p.is_dir() and p.name.startswith(_RENDER_PREFIXES)):
        for img in sorted(p for p in sub.rglob("*") if p.is_file() and p.suffix.lower() in _IMG_EXTS and p.stat().st_size > 0):
            dst = bundle_dir / "01_空间渲染与白模" / sub.name / img.relative_to(sub)
            _copy_nonempty(img, dst)
            low = f"{sub.name}/{img.name}".lower()
            kind, badge = ("cutaway", "剖切白模") if ("cutaway" in low or "剖切" in low) else (("clay", "精细白模") if ("clay" in low or "白模" in low) else ("pbr", "PBR光追"))
            renders.append({"rel": f"./{dst.relative_to(bundle_dir).as_posix()}", "name": img.stem, "kind": kind, "badge": badge})
    return renders


def _img_card(r: dict[str, str], cap_prefix: str = "") -> str:
    cap = html.escape(f"{cap_prefix}{r['name']}")
    return (
        f'<div class="img-card" data-kind="{r["kind"]}"><img src="{r["rel"]}" loading="lazy" onclick="openLb(this.src,\'{cap}\')">'
        f'<div class="cap"><span>{html.escape(r["name"])}</span><span class="badge">{r["badge"]}</span></div></div>'
    )


def _write_portfolio_docs(
    scene: ResolvedScene, bundle_dir: Path, renders: list[dict[str, str]], cad_previews: list[tuple[str, str]], elev_rels: list[str], bom_data: dict[str, object]
) -> tuple[Path, Path]:
    proj, vid, pal = html.escape(scene.base_shell.project_name), html.escape(scene.variant.variant_id), html.escape(scene.variant.style.palette_name)
    birds = [r for r in renders if "birdseye" in r["name"].lower() or "鸟瞰" in r["name"]]
    room_blocks: list[str] = []
    md_lines = [
        f"# {scene.base_shell.project_name}（{scene.variant.variant_id}）全屋设计交付成果总览\n",
        "> 推荐直接双击打开同目录下的 **[`全屋成果交互画册.html`](./全屋成果交互画册.html)** 进行分空间深色暗金交互浏览与大图放大审查。\n",
        f"- **风格色板**：`{scene.variant.style.palette_name}` ｜ **房间总数**：`{len(scene.rooms)}` ｜ "
        f"**套内净面积**：`{bom_data['total_room_floor_m2']} ㎡` ｜ **定制木作投影**：`{bom_data['total_cabinet_projection_m2']} ㎡`\n",
        "## 一、核心图纸与工程交付包索引\n",
    ]
    for sub_name in _MANAGED_DIRS:
        sub_dir = bundle_dir / sub_name
        if sub_dir.is_dir():
            files = sorted(p for p in sub_dir.rglob("*") if p.is_file() and p.stat().st_size > 0 and "textures/" not in p.as_posix())
            if files:
                md_lines.append(f"- **`{sub_name}/`**：" + " ｜ ".join(f"[`{p.name}`](./{p.relative_to(bundle_dir).as_posix()})" for p in files[:8]))
    md_lines.append("\n## 二、2D 平面、叠图校验与全屋定制立面图\n")
    for lbl, rel in cad_previews:
        md_lines.append(f"### {lbl}\n\n![{lbl}]({rel})\n")
    md_lines.append("## 三、分空间配置与渲染成果\n")
    if birds:
        md_lines.extend(["### 00｜全屋去顶鸟瞰总览\n"] + [f"![{b['name']}]({b['rel']})" for b in birds] + [""])

    for idx, room in enumerate(scene.rooms, start=1):
        area = round(Polygon(room.polygon).area / 1_000_000.0, 2)
        ritems = [it for it in scene.items if it.room_id == room.id]
        r_summary = "、".join(f"{it.name}({round(it.size_mm[0])}×{round(it.size_mm[1])}mm)" for it in ritems[:6]) or "基础硬装空间"
        matched = [r for r in renders if r not in birds and (room.id.lower() in r["name"].lower() or room.name.lower() in r["name"].lower())]
        grid_html = f'<div class="grid">{"".join(_img_card(r, f"{room.name} — ") for r in matched)}</div>' if matched else ""
        room_blocks.append(
            f'<div class="block"><div class="bhead"><h2>{idx:02d}｜{html.escape(room.name)} ({html.escape(room.id)})</h2>'
            f'<span>净面积 {area}㎡ ｜ 构件 {len(ritems)} 件：{html.escape(r_summary)}</span></div>{grid_html}</div>'
        )
        md_lines.append(f"### {idx:02d}｜{room.name} (`{room.id}` · {area}㎡)\n- 配置：{r_summary}\n")
        md_lines.extend(f"![{room.name}_{r['name']}]({r['rel']})\n" for r in matched)

    bird_html = f'<div class="block"><div class="bhead"><h2>00｜全屋鸟瞰总览</h2><span>1:1 几何与材质鸟瞰检视</span></div><div class="grid">{"".join(_img_card(b) for b in birds)}</div></div>' if birds else ""
    all_views_html = "".join(_img_card(r) for r in renders) or '<div class="block"><span>当前方案暂未生成 3D 渲染图，请查看「CAD平面与立面」及「3D模型与BOM清单」标签页。</span></div>'
    cad_cards_html = "".join(
        f'<div class="block cad"><div class="bhead"><h2>{html.escape(lbl)}</h2><span>{html.escape(rel)}</span></div><img src="{rel}" onclick="openLb(this.src,\'{html.escape(lbl)}\')"></div>'
        for lbl, rel in [*cad_previews, *((f"定制立面图 {Path(er).stem}", er) for er in elev_rels)]
    )
    file_links_html = "".join(
        f'<li><a href="./{p.relative_to(bundle_dir).as_posix()}">{html.escape(p.relative_to(bundle_dir).as_posix())}</a></li>'
        for sub_n in _MANAGED_DIRS if (bundle_dir / sub_n).is_dir()
        for p in sorted((bundle_dir / sub_n).rglob("*")) if p.is_file() and p.stat().st_size > 0 and "textures/" not in p.as_posix()
    )

    page = (
        f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{proj}（{vid}）全屋成果交互画册</title>'
        "<style>:root{--bg:#141311;--card:#1e1c19;--bd:#332e27;--gold:#c9a978;--gsoft:rgba(201,169,120,.16);--txt:#f3efe8;--mut:#a69f94}*{box-sizing:border-box;margin:0;padding:0}"
        'body{font-family:-apple-system,"PingFang SC",sans-serif;background:var(--bg);color:var(--txt);line-height:1.6;padding-bottom:56px}header{position:sticky;top:0;z-index:20;background:rgba(20,19,17,.94);backdrop-filter:blur(12px);border-bottom:1px solid var(--bd);padding:16px 28px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px}'
        "h1{font-size:19px}header p{font-size:12px;color:var(--mut)}.tabs{display:flex;gap:8px;flex-wrap:wrap}.tbtn{background:none;color:var(--mut);border:1px solid var(--bd);padding:7px 14px;border-radius:99px;cursor:pointer;font-size:13px}.tbtn.active{background:var(--gold);color:#161411;border-color:var(--gold);font-weight:600}"
        ".wrap{max-width:1640px;margin:0 auto;padding:24px 28px}.block{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:20px;margin-bottom:22px}.bhead{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:baseline;margin-bottom:12px}.bhead h2{font-size:17px;color:var(--gold)}.bhead span{font-size:12px;color:var(--mut)}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:16px}.img-card{background:#151412;border:1px solid var(--bd);border-radius:10px;overflow:hidden}.img-card img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;cursor:zoom-in}.cad img{width:100%;background:#fff;border-radius:8px;cursor:zoom-in;display:block}"
        ".cap{padding:9px 12px;display:flex;justify-content:space-between;font-size:12px}.badge{font-size:11px;padding:1px 8px;border-radius:99px;background:var(--gsoft);color:var(--gold)}ul.flist{padding-left:20px;columns:2;gap:28px}ul.flist li{margin-bottom:8px;font-size:13px}a{color:var(--gold);text-decoration:none}a:hover{text-decoration:underline}.hidden{display:none!important}"
        "#lb{position:fixed;inset:0;background:rgba(8,8,8,.94);z-index:99;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:24px}#lb img{max-width:94vw;max-height:86vh;border-radius:8px;background:#fff}#lb-cap{margin-top:12px;color:var(--gold);font-size:14px}</style></head><body>"
        f"<header><div><h1>{proj}（{vid}）全屋设计交付成果交互画册</h1><p>色板 {pal} ｜ {len(scene.rooms)} 大空间 ｜ 套内 {bom_data['total_room_floor_m2']}㎡ ｜ 定制投影 {bom_data['total_cabinet_projection_m2']}㎡ ｜ 渲染图 {len(renders)} 张</p></div>"
        '<div class="tabs"><button class="tbtn active" onclick="sw(\'rooms\',this)">① 分空间方案总览</button><button class="tbtn" onclick="sw(\'views\',this)">② 全部渲染与剖切图</button><button class="tbtn" onclick="sw(\'cad\',this)">③ CAD平面·叠图·定制立面</button><button class="tbtn" onclick="sw(\'files\',this)">④ 3D SketchUp与BOM清单</button></div></header>'
        f'<div class="wrap"><section id="tab-rooms">{bird_html}{"".join(room_blocks)}</section><section id="tab-views" class="hidden"><div class="grid">{all_views_html}</div></section><section id="tab-cad" class="hidden">{cad_cards_html}</section>'
        f'<section id="tab-files" class="hidden"><div class="block"><div class="bhead"><h2>工程交付文件清单（CAD / SketchUp / 立面 / BOM）</h2><span>点击可直接打开或下载</span></div><ul class="flist">{file_links_html}</ul></div></section></div>'
        '<div id="lb" class="hidden" onclick="closeLb()"><img id="lb-img" alt="zoom" onclick="event.stopPropagation()"><div id="lb-cap"></div></div>'
        "<script>function sw(id,b){['rooms','views','cad','files'].forEach(t=>document.getElementById('tab-'+t).classList.toggle('hidden',t!==id));document.querySelectorAll('.tbtn').forEach(x=>x.classList.remove('active'));b.classList.add('active')}"
        "function openLb(s,c){document.getElementById('lb-img').src=s;document.getElementById('lb-cap').textContent=c||'';document.getElementById('lb').classList.remove('hidden')}function closeLb(){document.getElementById('lb').classList.add('hidden')}document.addEventListener('keydown',e=>{if(e.key==='Escape')closeLb()});</script></body></html>\n"
    )

    html_path, md_path = bundle_dir / "全屋成果交互画册.html", bundle_dir / "交付成果总览.md"
    html_path.write_text(page, encoding="utf-8")
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return html_path, md_path


def export_project_bundle(state_path: Path, bundle_dir: Path | None = None) -> dict[str, object]:
    """Package CAD, 2D elevations, SketchUp 3D bridge, BOM, renders, and verified HTML/MD portfolio for any variant."""
    if not state_path.is_file():
        raise FileNotFoundError(f"Variant state file not found: {state_path}")
    state_path = state_path.resolve()
    variant_dir, scene = state_path.parent, solve_scene(load_scene(state_path))
    vid = scene.variant.variant_id
    out_bundle = (bundle_dir or (variant_dir / "bundle")).resolve()
    out_bundle.mkdir(parents=True, exist_ok=True)
    for sub_name in (s for s in _MANAGED_DIRS if (out_bundle / s).exists()):
        shutil.rmtree(out_bundle / sub_name)

    layout_svg, exports_dir, elev_src = variant_dir / "layout_2d.svg", variant_dir / "exports", variant_dir / "elevations"
    if not layout_svg.is_file() or layout_svg.stat().st_size <= 0:
        render_layout_2d_svg(scene, validate_scene(scene), layout_svg)
    if not (exports_dir / f"{vid}_plan.dxf").is_file() or not (exports_dir / f"{vid}_5sheets.dxf").is_file():
        export_layered_dxf(scene, exports_dir)
    if not (exports_dir / "bom.csv").is_file() or not (exports_dir / "bom.json").is_file():
        export_bom(scene, exports_dir)
    if not (elev_src / "all_millwork_elevations.svg").is_file():
        render_millwork_elevations(scene, elev_src)

    cad_dst = out_bundle / "02_CAD平面与叠图校验"
    _copy_nonempty(layout_svg, cad_dst / "01_全屋2D平面布置图.svg")
    has_png = _copy_nonempty(variant_dir / "layout_2d.png", cad_dst / "01_全屋2D平面布置图.png") is not None
    cad_previews = [("01｜全屋 2D 平面布置图", f"./02_CAD平面与叠图校验/01_全屋2D平面布置图.{'png' if has_png else 'svg'}")]
    ovl_dir = variant_dir / "overlay"
    if ovl_dir.is_dir():
        for ov in sorted(ovl_dir.iterdir()):
            if ov.suffix.lower() in {".png", ".svg"} and _copy_nonempty(ov, cad_dst / ov.name):
                if ov.suffix.lower() == ".png" or not (ovl_dir / f"{ov.stem}.png").is_file():
                    cad_previews.append((f"叠图校验 · {ov.stem}", f"./02_CAD平面与叠图校验/{ov.name}"))
    base_dir = (variant_dir / scene.variant.base_shell_path).resolve().parent
    for em in ("elevation_markers.png", "elevation_markers.svg"):
        _copy_nonempty(base_dir / em, cad_dst / em)
    for cad_fp in sorted(p for p in exports_dir.iterdir() if p.suffix.lower() in {".dxf", ".dwg"}):
        _copy_nonempty(cad_fp, cad_dst / cad_fp.name)

    elev_dst = out_bundle / "03_全屋定制立面展开图"
    elev_rels = [f"./03_全屋定制立面展开图/{ef.name}" for ef in sorted(elev_src.iterdir()) if ef.suffix.lower() in {".svg", ".png"} and _copy_nonempty(ef, elev_dst / ef.name)]
    rb_dst, cmd_path = _stage_models_and_skp(scene, variant_dir, exports_dir, out_bundle / "04_3D模型与SketchUp导入")
    bom_dst = out_bundle / "05_面积与报价清单BOM"
    for bf in ("bom.csv", "bom.json", "bom_quotation.csv"):
        _copy_nonempty(exports_dir / bf, bom_dst / bf)
    bom_data = json.loads((bom_dst / "bom.json").read_text(encoding="utf-8"))

    renders = _collect_renders(variant_dir, out_bundle)
    html_path, md_path = _write_portfolio_docs(scene, out_bundle, renders, cad_previews, elev_rels, bom_data)
    integrity = verify_bundle_integrity(out_bundle, strict=True)
    return {
        "ok": True, "project_name": scene.base_shell.project_name, "variant_id": vid, "bundle_dir": str(out_bundle),
        "room_count": len(scene.rooms), "render_count": len(renders), "portfolio_html": str(html_path),
        "overview_md": str(md_path), "skp_ruby_bridge": str(rb_dst), "skp_launcher_command": str(cmd_path), "integrity": integrity,
    }
