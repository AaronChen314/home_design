"""Portfolio HTML & Markdown renderer with uncertainty checklist and interactive overlay slider."""

from __future__ import annotations

import html
from pathlib import Path

from shapely.geometry import Polygon

from hd.spatial.solver import ResolvedScene


def collect_uncertainty_items(scene: ResolvedScene) -> list[dict[str, str]]:
    """Aggregate all inferred/estimated/unsure items across BaseShell and VariantState."""
    items: list[dict[str, str]] = []
    ul = scene.base_shell.underlay_meta
    if ul is not None and ul.quality_grade == "estimated_scale":
        items.append({
            "category": "比例估算",
            "target": "全屋比例",
            "status": "待复尺",
            "message": ul.scale_note or "输入户型图无精确标注尺寸，当前比例为估算值，开工前必须现场复尺",
        })
    for note in (*(scene.base_shell.uncertainties or []), *(scene.variant.uncertainties or [])):
        msg = note.message + (f"（暂按：{note.assumption}）" if note.assumption else "")
        items.append({
            "category": note.category,
            "target": note.target_id or "-",
            "status": "已确认" if note.confirmed else "待确认",
            "message": msg,
        })
    for wall in scene.active_walls:
        if wall.bearing_source == "inferred":
            items.append({
                "category": "承重推断",
                "target": wall.id,
                "status": "待确认",
                "message": f"墙体 '{wall.id}' 承重属性系按厚度/图面推断，拆改前请以物业原始结构图为准",
            })
    for op in scene.active_openings:
        if op.unsure:
            items.append({
                "category": "洞口参数",
                "target": op.id,
                "status": "待确认",
                "message": f"门窗洞口 '{op.id}'（{op.kind} {round(op.width_mm)}×{round(op.height_mm)}）窗台高/开向待现场复核",
            })
    return items


def _img_card(r: dict[str, str], cap_prefix: str = "") -> str:
    cap = html.escape(f"{cap_prefix}{r['name']}")
    return (
        f'<div class="img-card" data-kind="{r["kind"]}"><img src="{r["rel"]}" loading="lazy" onclick="openLb(this.src,\'{cap}\')">'
        f'<div class="cap"><span>{html.escape(r["name"])}</span><span class="badge">{r["badge"]}</span></div></div>'
    )


def _uncertainty_html(items: list[dict[str, str]]) -> str:
    if not items:
        return ""
    rows = "".join(
        f'<li><span class="badge">{html.escape(u["category"])} · {html.escape(u["status"])}</span> '
        f'<strong>{html.escape(u["target"])}</strong>：{html.escape(u["message"])}</li>'
        for u in items
    )
    return (
        '<div class="block warn-box"><div class="bhead"><h2>⚠ 待确认清单（开工 / 复尺必核）</h2>'
        f'<span>共 {len(items)} 项需与业主或物业结构图确认</span></div><ul class="ulist">{rows}</ul></div>'
    )


def _slider_compare_html(base_rel: str, top_rel: str, base_lbl: str, top_lbl: str) -> str:
    return (
        '<div class="block"><div class="bhead"><h2>原图 vs 方案交互叠图对比</h2>'
        f'<span>拖动滑块调节「{html.escape(top_lbl)}」叠加透明度（底图：{html.escape(base_lbl)}）</span></div>'
        '<div class="slider-bar"><label for="overlay-slider">方案透明度：<strong id="ovl-val">55%</strong></label>'
        '<input id="overlay-slider" type="range" min="0" max="100" value="55" oninput="setOvl(this.value)"></div>'
        f'<div class="cmp-stage"><img class="cmp-base" src="{base_rel}" alt="{html.escape(base_lbl)}">'
        f'<img id="cmp-top" class="cmp-top" src="{top_rel}" style="opacity:0.55" alt="{html.escape(top_lbl)}"></div></div>'
    )


def write_portfolio_docs(
    scene: ResolvedScene,
    bundle_dir: Path,
    renders: list[dict[str, str]],
    cad_previews: list[tuple[str, str]],
    elev_rels: list[str],
    bom_data: dict[str, object],
    managed_dirs: tuple[str, ...],
    *,
    underlay_rel: str | None = None,
) -> tuple[Path, Path, list[dict[str, str]]]:
    """Write portfolio HTML (with uncertainty list & overlay slider) and Markdown overview."""
    proj = html.escape(scene.base_shell.project_name)
    vid = html.escape(scene.variant.variant_id)
    pal = html.escape(scene.variant.style.palette_name)
    uncertainties = collect_uncertainty_items(scene)
    birds = [r for r in renders if "birdseye" in r["name"].lower() or "鸟瞰" in r["name"]]

    room_blocks: list[str] = []
    md_lines = [
        f"# {scene.base_shell.project_name}（{scene.variant.variant_id}）全屋设计交付成果总览\n",
        "> 推荐直接双击打开同目录下的 **[`全屋成果交互画册.html`](./全屋成果交互画册.html)** 进行分空间深色暗金交互浏览与大图放大审查。\n",
        f"- **风格色板**：`{scene.variant.style.palette_name}` ｜ **房间总数**：`{len(scene.rooms)}` ｜ "
        f"**套内净面积**：`{bom_data['total_room_floor_m2']} ㎡` ｜ **定制木作投影**：`{bom_data['total_cabinet_projection_m2']} ㎡`\n",
    ]
    if uncertainties:
        md_lines.append("## ⚠ 待确认清单（开工 / 复尺必核）\n")
        for u in uncertainties:
            md_lines.append(f"- **[{u['category']} · {u['status']}] `{u['target']}`**：{u['message']}")
        md_lines.append("")

    md_lines.append("## 一、核心图纸与工程交付包索引\n")
    for sub_name in managed_dirs:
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

    slider_html = ""
    if cad_previews:
        plan_lbl, plan_rel = cad_previews[0]
        if underlay_rel:
            slider_html = _slider_compare_html(underlay_rel, plan_rel, "原始底图参考", plan_lbl)
        elif len(cad_previews) >= 2:
            ovl_lbl, ovl_rel = cad_previews[1]
            slider_html = _slider_compare_html(ovl_rel, plan_rel, ovl_lbl, plan_lbl)

    bird_html = f'<div class="block"><div class="bhead"><h2>00｜全屋鸟瞰总览</h2><span>1:1 几何与材质鸟瞰检视</span></div><div class="grid">{"".join(_img_card(b) for b in birds)}</div></div>' if birds else ""
    all_views_html = "".join(_img_card(r) for r in renders) or '<div class="block"><span>当前方案暂未生成 3D 渲染图，请查看「CAD平面与立面」及「3D模型与BOM清单」标签页。</span></div>'
    cad_cards_html = slider_html + "".join(
        f'<div class="block cad"><div class="bhead"><h2>{html.escape(lbl)}</h2><span>{html.escape(rel)}</span></div><img src="{rel}" onclick="openLb(this.src,\'{html.escape(lbl)}\')"></div>'
        for lbl, rel in [*cad_previews, *((f"定制立面图 {Path(er).stem}", er) for er in elev_rels)]
    )
    file_links_html = "".join(
        f'<li><a href="./{p.relative_to(bundle_dir).as_posix()}">{html.escape(p.relative_to(bundle_dir).as_posix())}</a></li>'
        for sub_n in managed_dirs if (bundle_dir / sub_n).is_dir()
        for p in sorted((bundle_dir / sub_n).rglob("*")) if p.is_file() and p.stat().st_size > 0 and "textures/" not in p.as_posix()
    )
    warn_badge = f" ｜ 待确认 {len(uncertainties)} 项" if uncertainties else ""
    page = (
        f'<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{proj}（{vid}）全屋成果交互画册</title>'
        "<style>:root{--bg:#141311;--card:#1e1c19;--bd:#332e27;--gold:#c9a978;--gsoft:rgba(201,169,120,.16);--txt:#f3efe8;--mut:#a69f94}*{box-sizing:border-box;margin:0;padding:0}"
        'body{font-family:-apple-system,"PingFang SC",sans-serif;background:var(--bg);color:var(--txt);line-height:1.6;padding-bottom:56px}header{position:sticky;top:0;z-index:20;background:rgba(20,19,17,.94);backdrop-filter:blur(12px);border-bottom:1px solid var(--bd);padding:16px 28px;display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:12px}'
        "h1{font-size:19px}header p{font-size:12px;color:var(--mut)}.tabs{display:flex;gap:8px;flex-wrap:wrap}.tbtn{background:none;color:var(--mut);border:1px solid var(--bd);padding:7px 14px;border-radius:99px;cursor:pointer;font-size:13px}.tbtn.active{background:var(--gold);color:#161411;border-color:var(--gold);font-weight:600}"
        ".wrap{max-width:1640px;margin:0 auto;padding:24px 28px}.block{background:var(--card);border:1px solid var(--bd);border-radius:14px;padding:20px;margin-bottom:22px}.warn-box{border-color:var(--gold)}.bhead{display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:baseline;margin-bottom:12px}.bhead h2{font-size:17px;color:var(--gold)}.bhead span{font-size:12px;color:var(--mut)}"
        ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(360px,1fr));gap:16px}.img-card{background:#151412;border:1px solid var(--bd);border-radius:10px;overflow:hidden}.img-card img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;cursor:zoom-in}.cad img{width:100%;background:#fff;border-radius:8px;cursor:zoom-in;display:block}"
        ".cap{padding:9px 12px;display:flex;justify-content:space-between;font-size:12px}.badge{font-size:11px;padding:1px 8px;border-radius:99px;background:var(--gsoft);color:var(--gold)}ul.flist{padding-left:20px;columns:2;gap:28px}ul.flist li,ul.ulist li{margin-bottom:8px;font-size:13px}ul.ulist{padding-left:18px}a{color:var(--gold);text-decoration:none}a:hover{text-decoration:underline}.hidden{display:none!important}"
        ".slider-bar{display:flex;align-items:center;gap:14px;margin-bottom:12px;font-size:13px}.slider-bar input{flex:1;max-width:360px;accent-color:var(--gold)}.cmp-stage{position:relative;background:#fff;border-radius:8px;overflow:hidden}.cmp-stage img{width:100%;display:block}.cmp-top{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none}"
        "#lb{position:fixed;inset:0;background:rgba(8,8,8,.94);z-index:99;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:24px}#lb img{max-width:94vw;max-height:86vh;border-radius:8px;background:#fff}#lb-cap{margin-top:12px;color:var(--gold);font-size:14px}</style></head><body>"
        f"<header><div><h1>{proj}（{vid}）全屋设计交付成果交互画册</h1><p>色板 {pal} ｜ {len(scene.rooms)} 大空间 ｜ 套内 {bom_data['total_room_floor_m2']}㎡ ｜ 定制投影 {bom_data['total_cabinet_projection_m2']}㎡ ｜ 渲染图 {len(renders)} 张{warn_badge}</p></div>"
        '<div class="tabs"><button class="tbtn active" onclick="sw(\'rooms\',this)">① 分空间方案总览</button><button class="tbtn" onclick="sw(\'views\',this)">② 全部渲染与剖切图</button><button class="tbtn" onclick="sw(\'cad\',this)">③ CAD平面·叠图·定制立面</button><button class="tbtn" onclick="sw(\'files\',this)">④ 3D SketchUp与BOM清单</button></div></header>'
        f'<div class="wrap"><section id="tab-rooms">{_uncertainty_html(uncertainties)}{bird_html}{"".join(room_blocks)}</section><section id="tab-views" class="hidden"><div class="grid">{all_views_html}</div></section><section id="tab-cad" class="hidden">{cad_cards_html}</section>'
        f'<section id="tab-files" class="hidden"><div class="block"><div class="bhead"><h2>工程交付文件清单（CAD / SketchUp / 立面 / BOM）</h2><span>点击可直接打开或下载</span></div><ul class="flist">{file_links_html}</ul></div></section></div>'
        '<div id="lb" class="hidden" onclick="closeLb()"><img id="lb-img" alt="zoom" onclick="event.stopPropagation()"><div id="lb-cap"></div></div>'
        "<script>function sw(id,b){['rooms','views','cad','files'].forEach(t=>document.getElementById('tab-'+t).classList.toggle('hidden',t!==id));document.querySelectorAll('.tbtn').forEach(x=>x.classList.remove('active'));b.classList.add('active')}"
        "function setOvl(v){var e=document.getElementById('cmp-top');if(e)e.style.opacity=(Number(v)/100).toFixed(2);var t=document.getElementById('ovl-val');if(t)t.textContent=v+'%'}"
        "function openLb(s,c){document.getElementById('lb-img').src=s;document.getElementById('lb-cap').textContent=c||'';document.getElementById('lb').classList.remove('hidden')}function closeLb(){document.getElementById('lb').classList.add('hidden')}document.addEventListener('keydown',e=>{if(e.key==='Escape')closeLb()});</script></body></html>\n"
    )

    html_path, md_path = bundle_dir / "全屋成果交互画册.html", bundle_dir / "交付成果总览.md"
    html_path.write_text(page, encoding="utf-8")
    md_path.write_text("\n".join(md_lines) + "\n", encoding="utf-8")
    return html_path, md_path, uncertainties
