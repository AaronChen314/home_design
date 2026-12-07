"""Self-contained interactive Shanghai quotation workbench HTML generator (Old-Money dark-gold + A4 print)."""

from __future__ import annotations

import html
import json
from pathlib import Path

from hd.quotation.models import ProjectQuotation


def write_quotation_workbench_html(quote: ProjectQuotation, html_path: Path) -> Path:
    """Write zero-CDN interactive 3-tier Shanghai hardscape/material/millwork quotation workbench HTML."""
    html_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(quote.model_dump(mode="json"), ensure_ascii=False).replace("</", "<\\/")
    title_esc = html.escape(f"{quote.city}全案硬装·主材·全屋定制报价工作台 — {quote.variant_id}")

    doc = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title_esc}</title><style>
:root{{--bg:#131210;--card:#1b1916;--card2:#23201b;--bd:#352f27;--gold:#c9a978;--ghi:#e5c899;--gsoft:rgba(201,169,120,.15);--txt:#f4efe6;--mut:#9f978b;--hs:#d69964;--mm:#c9a978;--mw:#84b095}}
*{{box-sizing:border-box;margin:0;padding:0}}body{{font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--txt);line-height:1.55;font-variant-numeric:tabular-nums;padding-bottom:60px}}
.top{{position:sticky;top:0;z-index:30;background:rgba(19,18,16,.95);backdrop-filter:blur(12px);border-bottom:1px solid var(--bd);padding:14px 24px;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px}}
.top h1{{font-size:18px;letter-spacing:.4px;color:var(--ghi)}}.top p{{font-size:12px;color:var(--mut)}}.acts{{display:flex;gap:8px;flex-wrap:wrap}}
button{{font-family:inherit;cursor:pointer;border:1px solid var(--bd);background:var(--card2);color:var(--txt);padding:7px 13px;border-radius:8px;font-size:12.5px;transition:.15s}}
button:hover{{border-color:var(--gold);color:var(--ghi)}}button.pri{{background:var(--gold);color:#171410;border-color:var(--gold);font-weight:600}}button.pri:hover{{background:var(--ghi)}}
.wrap{{max-width:1620px;margin:0 auto;padding:18px 24px}}.kpis{{display:grid;grid-template-columns:1.35fr 1fr 1fr 1fr 1.15fr;gap:12px;margin-bottom:14px}}
@media(max-width:1180px){{.kpis{{grid-template-columns:repeat(auto-fit,minmax(220px,1fr))}}}}
.kpi{{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:14px 16px}}.kpi.hero{{border-color:var(--gold);background:linear-gradient(145deg,#211d17,#181613)}}
.kpi .lbl{{font-size:12px;color:var(--mut);display:flex;justify-content:space-between;align-items:center}}.kpi .val{{font-size:23px;font-weight:700;color:var(--ghi);margin:4px 0 2px}}.kpi .sub{{font-size:11.5px;color:var(--mut)}}
.toggles{{display:flex;gap:14px;flex-wrap:wrap;margin-top:6px;font-size:12px;color:var(--txt)}}.toggles label{{display:inline-flex;align-items:center;gap:5px;cursor:pointer}}
.rbar-box{{background:var(--card);border:1px solid var(--bd);border-radius:11px;padding:11px 16px;margin-bottom:14px}}.rbar{{height:10px;border-radius:99px;overflow:hidden;display:flex;background:#100f0d;margin:6px 0}}
.rseg-hs{{background:var(--hs)}}.rseg-mm{{background:var(--mm)}}.rseg-mw{{background:var(--mw)}}.rleg{{display:flex;justify-content:space-between;flex-wrap:wrap;gap:10px;font-size:12px;color:var(--mut)}}
.dot{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}}.ctrl{{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:13px 16px;margin-bottom:16px;display:flex;flex-direction:column;gap:10px}}
.crow{{display:flex;align-items:center;flex-wrap:wrap;gap:7px}}.clbl{{font-size:12px;color:var(--mut);min-width:74px;font-weight:600}}
.chip{{border-radius:99px;padding:5px 12px;font-size:12px;background:#161411;color:var(--mut)}}.chip.active{{background:var(--gold);color:#15130f;border-color:var(--gold);font-weight:600}}.chip small{{opacity:.82;margin-left:4px}}
.tabs{{display:flex;gap:8px;margin-bottom:14px;flex-wrap:wrap;border-bottom:1px solid var(--bd);padding-bottom:10px}}.tbtn{{border-radius:99px;padding:7px 16px;font-size:13px;color:var(--mut)}}
.tbtn.active{{background:var(--gsoft);color:var(--ghi);border-color:var(--gold);font-weight:600}}.panel{{background:var(--card);border:1px solid var(--bd);border-radius:12px;padding:16px;overflow-x:auto}}.hidden{{display:none!important}}
table{{width:100%;border-collapse:collapse;font-size:12.5px}}th,td{{padding:8px 9px;border-bottom:1px solid #28241e;text-align:left;vertical-align:top}}
th{{color:var(--gold);font-weight:600;background:#171512;white-space:nowrap;position:sticky;top:0}}td.num,th.num{{text-align:right;white-space:nowrap}}
tr.off{{opacity:.38;text-decoration:line-through}}tr:hover{{background:rgba(201,169,120,.05)}}
.tag{{display:inline-block;padding:1px 7px;border-radius:5px;font-size:11px;font-weight:600;white-space:nowrap}}.tag-hs{{background:rgba(214,153,100,.16);color:var(--hs)}}.tag-mm{{background:rgba(201,169,120,.17);color:var(--ghi)}}.tag-mw{{background:rgba(132,176,149,.17);color:var(--mw)}}
.fm{{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:#b8afa2;margin-top:2px}}.sp{{font-size:11.5px;color:var(--mut);margin-top:2px}}
input.ed{{width:82px;background:#12110e;color:var(--ghi);border:1px solid var(--bd);border-radius:6px;padding:4px 6px;text-align:right;font-family:inherit;font-size:12.5px}}input.ed:focus{{outline:none;border-color:var(--gold)}}
.cgrid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(470px,1fr));gap:14px}}@media(max-width:600px){{.cgrid{{grid-template-columns:1fr}}}}
.ccard{{background:#171512;border:1px solid var(--bd);border-radius:11px;padding:15px;display:flex;flex-direction:column;gap:10px}}.chead{{display:flex;justify-content:space-between;align-items:flex-start;gap:10px;border-bottom:1px solid #29251f;padding-bottom:9px}}
.chead h3{{font-size:15px;color:var(--ghi)}}.cprice{{font-size:18px;font-weight:700;color:var(--gold);text-align:right}}.cmeta{{display:flex;flex-wrap:wrap;gap:7px;font-size:11.5px;color:var(--mut)}}
.badge-lod{{background:rgba(132,176,149,.16);border:1px solid rgba(132,176,149,.4);color:#a7d3b7;padding:4px 9px;border-radius:7px;font-size:11.5px}}.cfoot{{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;padding-top:6px;border-top:1px dashed #2c2720;font-size:12px}}
a.elnk{{color:var(--gold);text-decoration:none;border:1px solid var(--bd);padding:3px 9px;border-radius:6px;font-size:11.5px}}a.elnk:hover{{border-color:var(--gold);background:var(--gsoft)}}
.t3grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-bottom:20px}}@media(max-width:960px){{.t3grid{{grid-template-columns:1fr}}}}
.tcard{{background:#171512;border:1px solid var(--bd);border-radius:11px;padding:16px}}.tcard.cur{{border-color:var(--gold);box-shadow:0 0 0 1px rgba(201,169,120,.3)}}
.brow{{display:grid;grid-template-columns:150px 1fr 210px;align-items:center;gap:12px;padding:7px 0;border-bottom:1px solid #25211b;font-size:12.5px}}
@media print{{
  @page{{size:A4 landscape;margin:10mm}}body{{background:#fff!important;color:#111!important;padding:0;font-size:10.5pt}}
  .top{{position:static;background:#fff;border-bottom:2px solid #222;padding:6px 0}}.top h1,.kpi .val,.chead h3,.cprice,th{{color:#111!important}}
  .no-print,.acts,.ctrl,.tabs{{display:none!important}}.wrap{{max-width:100%;padding:8px 0}}
  .kpi,.rbar-box,.panel,.ccard,.tcard{{background:#fff!important;border:1px solid #bbb!important;box-shadow:none!important;break-inside:avoid}}
  .hidden.print-show{{display:block!important;margin-top:14px}}th,td{{border-bottom:1px solid #ddd!important;color:#111!important}}
  input.ed{{border:none!important;background:transparent!important;color:#111!important;width:64px;padding:0}}
}}
</style></head><body>
<header class="top">
  <div><h1 id="hdr-title">{title_esc}</h1><p id="hdr-sub"></p></div>
  <div class="acts no-print">
    <button onclick="resetEdits()">↺ 重置手动改价</button>
    <button onclick="exportLiveCsv()">⬇ 导出当前调整后报价单 (.csv)</button>
    <button class="pri" onclick="window.print()">🖨 打印 / 导出 PDF</button>
  </div>
</header>
<div class="wrap">
  <div class="kpis">
    <div class="kpi hero">
      <div class="lbl"><span>含税工程总预算 (¥)</span><span id="kpi-tier-tag" class="tag tag-mm"></span></div>
      <div class="val" id="kpi-grand">¥0.00</div><div class="sub" id="kpi-direct">直接工程费：¥0.00</div>
      <div class="toggles no-print">
        <label><input type="checkbox" id="chk-mgmt" checked onchange="toggleFee()"> 工程管理费 (<span id="lbl-mgmt-pct"></span>%): <b id="kpi-mgmt"></b></label>
        <label><input type="checkbox" id="chk-tax" checked onchange="toggleFee()"> 税金 (<span id="lbl-tax-pct"></span>%): <b id="kpi-tax"></b></label>
      </div>
    </div>
    <div class="kpi"><div class="lbl">套内单方造价 (元/㎡)</div><div class="val" id="kpi-m2">¥0</div><div class="sub" id="kpi-area-sub"></div></div>
    <div class="kpi"><div class="lbl"><span>① 硬装施工基装</span><span id="pct-hs">0%</span></div><div class="val" id="kpi-hs" style="color:var(--hs)">¥0</div><div class="sub">人工 + 辅材 + 墙顶漆基础施工</div></div>
    <div class="kpi"><div class="lbl"><span>② 主材石材门窗洁具</span><span id="pct-mm">0%</span></div><div class="val" id="kpi-mm">¥0</div><div class="sub">地板地砖 · 奢石台面 · 门窗卫浴灯具</div></div>
    <div class="kpi"><div class="lbl"><span>③ 全屋定制(基价+五金灯光奢石增项)</span><span id="pct-mw">0%</span></div><div class="val" id="kpi-mw" style="color:var(--mw)">¥0</div><div class="sub" id="sub-mw"></div></div>
  </div>
  <div class="rbar-box">
    <div class="rleg">
      <span><i class="dot" style="background:var(--hs)"></i>① 硬装施工基装 <b id="leg-hs"></b></span>
      <span><i class="dot" style="background:var(--mm)"></i>② 主材石材门窗洁具 <b id="leg-mm"></b></span>
      <span><i class="dot" style="background:var(--mw)"></i>③ 全屋定制木作 <b id="leg-mw"></b></span>
      <span id="leg-halfpack"></span>
    </div>
    <div class="rbar"><div id="bar-hs" class="rseg-hs"></div><div id="bar-mm" class="rseg-mm"></div><div id="bar-mw" class="rseg-mw"></div></div>
  </div>
  <div class="ctrl no-print">
    <div class="crow"><span class="clbl">上海三档行情</span><div id="tier-btns" class="crow"></div></div>
    <div class="crow"><span class="clbl">板块筛选</span><div id="pillar-btns" class="crow"></div></div>
    <div class="crow"><span class="clbl">空间筛选</span><div id="room-btns" class="crow"></div></div>
  </div>
  <div class="tabs no-print">
    <button class="tbtn active" onclick="setTab('lines',this)">① 分空间硬装·主材·定制总明细</button>
    <button class="tbtn" onclick="setTab('cabs',this)">② 全屋定制柜专项报价表 (投影基价 + 五金灯光奢石增项)</button>
    <button class="tbtn" onclick="setTab('comp',this)">③ 上海三档预算对比与空间造价分布</button>
  </div>
  <section id="tab-lines" class="panel"><table><thead><tr>
    <th class="no-print">计入</th><th>序号</th><th>板块 / 类别</th><th>所属空间</th><th>项目名称 · 几何计算式溯源 · 上海工艺品牌说明</th>
    <th>单位</th><th class="num">数量</th><th class="num">人工</th><th class="num">辅材</th><th class="num" id="th-main">主材/产品</th>
    <th class="num">综合单价(元)</th><th class="num">合价(元)</th>
  </tr></thead><tbody id="lines-tbody"></tbody></table></section>
  <section id="tab-cabs" class="panel hidden print-show"><div id="cabs-box" class="cgrid"></div></section>
  <section id="tab-comp" class="panel hidden"><div id="tier-comp" class="t3grid"></div><h3 style="color:var(--ghi);font-size:15px;margin-bottom:10px">各空间造价分布（硬装 + 主材 + 全屋定制）</h3><div id="room-bars"></div></section>
</div>
<script>
const Q = {payload}, $ = id => document.getElementById(id);
const TIERS = {{standard:"品质刚改档 (Standard)",premium:"轻奢老钱档 (Premium)",luxury:"高定奢宅档 (Luxury)"}};
const PILLARS = {{all:"全部三板块",hardscape:"① 仅看硬装基装",main_material:"② 仅看主材洁具门窗",millwork:"③ 仅看全屋定制",half_pack:"仅看纯半包人工+辅材(剥离主材列)"}};
const PNAME = {{hardscape:"① 硬装基装",main_material:"② 主材洁具",millwork:"③ 全屋定制"}}, PTAG = {{hardscape:"tag-hs",main_material:"tag-mm",millwork:"tag-mw"}};
const S = {{tier:Q.active_tier||"premium",pillar:"all",room:"all",incMgmt:true,incTax:true,on:{{}},qty:{{}},uovr:{{}}}};
Q.lines.forEach(l=>{{S.on[l.line_id]=true;S.qty[l.line_id]=l.quantity;}});
const r2 = v => Math.round((v + Number.EPSILON)*100)/100, fmt = v => v.toLocaleString("zh-CN",{{minimumFractionDigits:2,maximumFractionDigits:2}});
const esc = s => String(s??"").replace(/[&<>"']/g,c=>({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}}[c]));

function fmtFactory(ref){{
  if(!ref||typeof ref!=="object")return "";
  if(ref.summary)return String(ref.summary);
  const p=[], sh=ref.nested_sheets_1220x2440??ref.total_sheets??ref.nested_sheet_count??ref.sheets, ut=ref.utilization_pct??ref.overall_utilization_pct??ref.sheet_utilization_pct;
  const bm=ref.board_18_25_m2, bt=ref.unique_board_types??ref.part_count, fc=ref.est_factory_cost_rmb??ref.factory_floor_cost??ref.estimated_factory_cost??ref.factory_cost_rmb;
  if(sh!=null)p.push(`1220×2440大板 ${{sh}}张`); if(ut!=null)p.push(`套料利用率 ${{ut}}%`);
  if(bm!=null)p.push(`18/25mm板 ${{bm}}㎡`); else if(bt!=null)p.push(`板件规格 ${{bt}}种`);
  if(fc!=null)p.push(`工厂拆单底价 ¥${{fmt(Number(fc))}}`);
  return p.length?p.join(" ｜ "):Object.entries(ref).map(([k,v])=>`${{k}}: ${{v}}`).join(" ｜ ");
}}
function linePricing(l,tier,halfPack){{
  const tp=(l.tier_prices&&l.tier_prices[tier])||{{labor:l.labor_unit,aux:l.aux_unit,main:l.main_unit}};
  const q=Math.max(0,Number(S.qty[l.line_id]??l.quantity)||0), lab=Number(tp.labor||0), aux=Number(tp.aux||0), mn=halfPack?0:Number(tp.main||0);
  const defUnit=r2(lab+aux+mn), hasOvr=!halfPack&&tier===S.tier&&S.uovr[l.line_id]!==undefined;
  const unit=hasOvr?r2(Math.max(0,Number(S.uovr[l.line_id])||0)):defUnit;
  const sub=hasOvr?r2(q*unit):r2(r2(q*lab)+r2(q*aux)+r2(q*mn)), note=(l.tier_notes&&l.tier_notes[tier])||l.spec_note||"";
  return {{q,lab,aux,mn,unit,sub,note,on:!!S.on[l.line_id]}};
}}
function calcTotals(tier,halfPack){{
  let hs=0,mm=0,mwB=0,mwA=0,hpOnly=0; const byRoom={{}};
  Q.room_totals.forEach(r=>{{byRoom[r.room_id]={{hs:0,mm:0,mw:0,tot:0}};}});
  Q.lines.forEach(l=>{{
    const p=linePricing(l,tier,halfPack); if(!p.on)return;
    hpOnly=r2(hpOnly+r2(p.q*p.lab)+r2(p.q*p.aux));
    if(l.pillar==="hardscape")hs=r2(hs+p.sub); else if(l.pillar==="main_material")mm=r2(mm+p.sub); else if(l.is_addon)mwA=r2(mwA+p.sub); else mwB=r2(mwB+p.sub);
    if(!byRoom[l.room_id])byRoom[l.room_id]={{hs:0,mm:0,mw:0,tot:0}}; const br=byRoom[l.room_id];
    if(l.pillar==="hardscape")br.hs=r2(br.hs+p.sub); else if(l.pillar==="main_material")br.mm=r2(br.mm+p.sub); else br.mw=r2(br.mw+p.sub);
    br.tot=r2(br.hs+br.mm+br.mw);
  }});
  const mw=r2(mwB+mwA), dir=r2(hs+mm+mw), mgmt=S.incMgmt?r2(dir*Q.management_fee_pct/100):0;
  const tax=S.incTax?r2((dir+mgmt)*Q.tax_pct/100):0, grand=r2(dir+mgmt+tax), m2=r2(grand/Math.max(1,Q.net_floor_area_m2));
  return {{hs,mm,mwB,mwA,mw,dir,mgmt,tax,grand,m2,hpOnly,byRoom}};
}}
function refreshSummaryAndSecondary(){{
  const hp=S.pillar==="half_pack", T=calcTotals(S.tier,hp);
  $("hdr-sub").textContent=`城市：${{Q.city}} ｜ 方案：${{Q.variant_id}} ｜ 色板：${{Q.palette_name}} ｜ 套内净面积：${{Q.net_floor_area_m2}}㎡ ｜ 明细 ${{Q.lines.length}} 项 · 定制柜 ${{Q.cabinets.length}} 组`;
  $("kpi-tier-tag").textContent=TIERS[S.tier]||S.tier; $("lbl-mgmt-pct").textContent=Q.management_fee_pct; $("lbl-tax-pct").textContent=Q.tax_pct;
  $("kpi-grand").textContent=`¥${{fmt(T.grand)}}`; $("kpi-direct").textContent=`直接工程费合计：¥${{fmt(T.dir)}}${{hp?" (纯半包剥离主材视图)":""}}`;
  $("kpi-mgmt").textContent=`¥${{fmt(T.mgmt)}}`; $("kpi-tax").textContent=`¥${{fmt(T.tax)}}`; $("kpi-m2").textContent=`¥${{fmt(T.m2)}}`;
  $("kpi-area-sub").textContent=`按套内 ${{Q.net_floor_area_m2}}㎡ 折算 (直接费单方 ¥${{fmt(r2(T.dir/Math.max(1,Q.net_floor_area_m2)))}}/㎡)`;
  $("kpi-hs").textContent=`¥${{fmt(T.hs)}}`; $("kpi-mm").textContent=`¥${{fmt(T.mm)}}`; $("kpi-mw").textContent=`¥${{fmt(T.mw)}}`;
  $("sub-mw").textContent=`投影基价 ¥${{fmt(T.mwB)}} + 增项 ¥${{fmt(T.mwA)}}`;
  const d=Math.max(.01,T.dir), pH=r2(T.hs/d*100), pM=r2(T.mm/d*100), pW=Math.max(0,r2(100-pH-pM));
  $("pct-hs").textContent=`${{pH}}%`; $("pct-mm").textContent=`${{pM}}%`; $("pct-mw").textContent=`${{pW}}%`;
  $("leg-hs").textContent=`¥${{fmt(T.hs)}} (${{pH}}%)`; $("leg-mm").textContent=`¥${{fmt(T.mm)}} (${{pM}}%)`; $("leg-mw").textContent=`¥${{fmt(T.mw)}} (${{pW}}%)`;
  $("leg-halfpack").textContent=`全屋纯人工+辅材底盘：¥${{fmt(T.hpOnly)}}`;
  $("bar-hs").style.width=`${{pH}}%`; $("bar-mm").style.width=`${{pM}}%`; $("bar-mw").style.width=`${{pW}}%`;
  renderControls(T); renderCabinets(hp); renderComparison();
}}
function renderControls(T){{
  $("tier-btns").innerHTML=Object.entries(TIERS).map(([k,v])=>`<button class="chip ${{S.tier===k?"active":""}}" onclick="switchTier('${{k}}')">${{esc(v)}}</button>`).join("");
  $("pillar-btns").innerHTML=Object.entries(PILLARS).map(([k,v])=>`<button class="chip ${{S.pillar===k?"active":""}}" onclick="switchPillar('${{k}}')">${{esc(v)}}</button>`).join("");
  const rc=[`<button class="chip ${{S.room==="all"?"active":""}}" onclick="switchRoom('all')">全部空间<small>¥${{fmt(T.dir)}}</small></button>`];
  Q.room_totals.forEach(r=>rc.push(`<button class="chip ${{S.room===r.room_id?"active":""}}" onclick="switchRoom('${{esc(r.room_id)}}')">${{esc(r.room_name)}}<small>¥${{fmt((T.byRoom[r.room_id]||{{tot:0}}).tot)}}</small></button>`));
  $("room-btns").innerHTML=rc.join("");
}}
function renderLinesTable(){{
  const hp=S.pillar==="half_pack", rows=[]; let idx=0; $("th-main").textContent=hp?"主材(已剥离)":"主材/产品";
  Q.lines.forEach(l=>{{
    if((S.room!=="all"&&l.room_id!==S.room)||(S.pillar!=="all"&&!hp&&l.pillar!==S.pillar))return;
    const p=linePricing(l,S.tier,hp); if(hp&&(p.lab+p.aux)<=0)return; idx+=1;
    rows.push(`<tr id="tr-${{esc(l.line_id)}}" class="${{p.on?"":"off"}}">
      <td class="no-print"><input type="checkbox" ${{p.on?"checked":""}} onchange="toggleRow('${{esc(l.line_id)}}',this.checked)"></td><td>${{idx}}</td>
      <td><span class="tag ${{PTAG[l.pillar]}}">${{PNAME[l.pillar]}}</span><div class="sp">${{esc(l.category)}}</div></td><td>${{esc(l.room_name)}}</td>
      <td><b>${{esc(l.title)}}</b><div class="fm">算式：${{esc(l.formula)}}</div><div class="sp">工艺/品牌：${{esc(p.note)}}</div></td><td>${{esc(l.unit)}}</td>
      <td class="num"><input class="ed" type="number" step="0.01" min="0" value="${{p.q}}" oninput="editQty('${{esc(l.line_id)}}',this.value)"></td>
      <td class="num">${{fmt(p.lab)}}</td><td class="num">${{fmt(p.aux)}}</td><td class="num">${{hp?"—":fmt(p.mn)}}</td>
      <td class="num"><input class="ed" type="number" step="1" min="0" ${{hp?"disabled":""}} value="${{p.unit}}" oninput="editUnit('${{esc(l.line_id)}}',this.value)"></td>
      <td class="num"><b id="sub-${{esc(l.line_id)}}">¥${{fmt(p.sub)}}</b></td></tr>`);
  }});
  $("lines-tbody").innerHTML=rows.join("")||`<tr><td colspan="12" style="text-align:center;color:var(--mut);padding:22px">当前筛选条件下暂无明细项</td></tr>`;
}}
function renderCabinets(hp){{
  const cards=[];
  Q.cabinets.forEach(c=>{{
    if(S.room!=="all"&&c.room_id!==S.room)return;
    const cl=Q.lines.filter(l=>l.cabinet_id===c.item_id), bl=cl.filter(l=>!l.is_addon), al=cl.filter(l=>l.is_addon);
    let bUnit=c.base_unit_price, bUnitSym="㎡", bCost=0, aCost=0;
    if(cl.length){{ bl.forEach(l=>{{const p=linePricing(l,S.tier,hp);bUnit=p.unit;bUnitSym=l.unit||"㎡";if(p.on)bCost=r2(bCost+p.sub);}}); al.forEach(l=>{{const p=linePricing(l,S.tier,hp);if(p.on)aCost=r2(aCost+p.sub);}}); }}
    else{{ bCost=c.base_cost; aCost=c.addon_cost; }}
    const tot=r2(bCost+aCost), dm=c.dimensions_mm||[0,0,0], fref=fmtFactory(c.factory_sheet_ref);
    const addHtml=al.length?al.map(l=>{{const p=linePricing(l,S.tier,hp);return `<div style="display:flex;justify-content:space-between;font-size:12px;padding:3px 0;border-bottom:1px dotted #28231d;opacity:${{p.on?1:.4}}"><span>+ ${{esc(l.title)}} <small style="color:var(--mut)">(${{p.q}}${{esc(l.unit)}} × ¥${{fmt(p.unit)}})</small></span><b>¥${{fmt(p.on?p.sub:0)}}</b></div>`;}}).join(""):`<div class="sp">${{esc(c.addon_summary||"标准五金含投影基价内，无额外增项")}}</div>`;
    cards.push(`<div class="ccard"><div class="chead"><div><h3>${{esc(c.name)}} <small style="color:var(--mut);font-weight:400">(${{esc(c.item_id)}})</small></h3>
      <div class="cmeta"><span>空间：${{esc(c.room_name)}}</span><span>宽×深×高：${{dm[0]}}×${{dm[1]}}×${{dm[2]}} mm</span><span>投影：${{c.projection_area_m2}}㎡</span><span>预估展开：${{c.unfolded_est_m2}}㎡</span></div></div>
      <div><div class="cprice">¥${{fmt(tot)}}</div><div class="sp" style="text-align:right">单柜合价</div></div></div>
      <div style="font-size:12.5px;background:#13110e;padding:8px 10px;border-radius:7px;display:flex;justify-content:space-between"><span><b>投影基价</b>（¥${{fmt(bUnit)}}/${{esc(bUnitSym)}} · ${{esc(c.projection_formula)}}）</span><b>¥${{fmt(bCost)}}</b></div>
      <div><div class="sp" style="margin-bottom:4px">增项清单（小计 ¥${{fmt(aCost)}}）：</div>${{addHtml}}</div>
      ${{fref?`<div class="badge-lod">LOD-350 工厂大板套料拆单底价对照：${{esc(fref)}}</div>`:""}}
      <div class="cfoot"><span class="sp">${{esc(c.addon_summary)}}</span>${{c.elevation_svg_rel?`<a class="elnk" href="${{esc(c.elevation_svg_rel)}}" target="_blank">📐 2D立面展开图</a>`:""}}</div></div>`);
  }});
  $("cabs-box").innerHTML=cards.join("")||`<div class="sp">当前空间筛选下无定制柜体</div>`;
}}
function renderComparison(){{
  $("tier-comp").innerHTML=Object.entries(TIERS).map(([tk,tl])=>{{
    const t=calcTotals(tk,false), cur=tk===S.tier;
    return `<div class="tcard ${{cur?"cur":""}}"><div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px"><b style="color:var(--ghi);font-size:15px">${{esc(tl)}}</b>${{cur?`<span class="tag tag-mm">当前选中档位</span>`:`<button onclick="switchTier('${{tk}}')">切换至此档</button>`}}</div>
      <div style="font-size:24px;font-weight:700;color:var(--gold);margin-bottom:8px">¥${{fmt(t.grand)}} <small style="font-size:12px;color:var(--mut);font-weight:400">¥${{fmt(t.m2)}}/㎡</small></div>
      <div class="sp">① 硬装施工基装：¥${{fmt(t.hs)}}</div><div class="sp">② 主材石材门窗洁具：¥${{fmt(t.mm)}}</div><div class="sp">③ 全屋定制木作：¥${{fmt(t.mw)}}</div>
      <div class="sp" style="margin-top:4px;border-top:1px solid #29241e;padding-top:4px">直接工程费：¥${{fmt(t.dir)}} ｜ 管理费+税：¥${{fmt(r2(t.mgmt+t.tax))}}</div></div>`;
  }}).join("");
  const T=calcTotals(S.tier,S.pillar==="half_pack"); let mx=1; Q.room_totals.forEach(r=>{{mx=Math.max(mx,(T.byRoom[r.room_id]||{{tot:0}}).tot);}});
  $("room-bars").innerHTML=Q.room_totals.map(r=>{{
    const b=T.byRoom[r.room_id]||{{hs:0,mm:0,mw:0,tot:0}}, wH=r2(b.hs/mx*100), wM=r2(b.mm/mx*100), wW=r2(b.mw/mx*100);
    return `<div class="brow"><div><b>${{esc(r.room_name)}}</b> <small style="color:var(--mut)">${{r.area_m2>0?r.area_m2+"㎡":""}}</small></div>
      <div class="rbar" style="height:13px;margin:0"><div class="rseg-hs" style="width:${{wH}}%"></div><div class="rseg-mm" style="width:${{wM}}%"></div><div class="rseg-mw" style="width:${{wW}}%"></div></div>
      <div style="text-align:right"><b>¥${{fmt(b.tot)}}</b> <small style="color:var(--mut)">(${{r2(b.tot/Math.max(.01,T.dir)*100)}}%)</small></div></div>`;
  }}).join("");
}}
function switchTier(t){{S.tier=t;S.uovr={{}};renderAll();}}
function switchPillar(p){{S.pillar=p;renderAll();}}
function switchRoom(r){{S.room=r;renderAll();}}
function toggleFee(){{S.incMgmt=$("chk-mgmt").checked;S.incTax=$("chk-tax").checked;refreshSummaryAndSecondary();}}
function toggleRow(id,on){{S.on[id]=on;const tr=$("tr-"+id);if(tr)tr.classList.toggle("off",!on);refreshSummaryAndSecondary();}}
function editQty(id,val){{S.qty[id]=Math.max(0,Number(val)||0);updateRowSub(id);refreshSummaryAndSecondary();}}
function editUnit(id,val){{S.uovr[id]=Math.max(0,Number(val)||0);updateRowSub(id);refreshSummaryAndSecondary();}}
function updateRowSub(id){{const l=Q.lines.find(x=>x.line_id===id);if(!l)return;const el=$("sub-"+id);if(el)el.textContent="¥"+fmt(linePricing(l,S.tier,S.pillar==="half_pack").sub);}}
function resetEdits(){{S.uovr={{}};Q.lines.forEach(l=>{{S.on[l.line_id]=true;S.qty[l.line_id]=l.quantity;}});renderAll();}}
function setTab(id,btn){{["lines","cabs","comp"].forEach(k=>$("tab-"+k).classList.toggle("hidden",k!==id));document.querySelectorAll(".tbtn").forEach(b=>b.classList.remove("active"));btn.classList.add("active");}}
function csvCell(v){{const s=String(v??"");return /[",\\n\\r]/.test(s)?`"${{s.replace(/"/g,'""')}}"`:s;}}
function exportLiveCsv(){{
  const hp=S.pillar==="half_pack", T=calcTotals(S.tier,hp);
  const rows=[["序号","计入状态","费用板块","类别","所属空间","项目名称","单位","工程量","人工单价(元)","辅材单价(元)","主材/产品单价(元)","综合单价(元)","合价(元)","几何计算式溯源","上海工艺与品牌标准"]];
  Q.lines.forEach((l,i)=>{{const p=linePricing(l,S.tier,hp);rows.push([i+1,p.on?"计入":"已剔除",PNAME[l.pillar],l.category,l.room_name,l.title,l.unit,p.q,p.lab.toFixed(2),p.aux.toFixed(2),p.mn.toFixed(2),p.unit.toFixed(2),(p.on?p.sub:0).toFixed(2),l.formula,p.note]);}});
  rows.push(["汇总-1","汇总","① 硬装基装","板块小计","全屋","硬装施工基装小计","项",1,"","","","",T.hs.toFixed(2),"∑硬装",TIERS[S.tier]]);
  rows.push(["汇总-2","汇总","② 主材洁具","板块小计","全屋","主材石材门窗洁具小计","项",1,"","","","",T.mm.toFixed(2),"∑主材",TIERS[S.tier]]);
  rows.push(["汇总-3","汇总","③ 全屋定制","板块小计","全屋","全屋定制木作小计","项",1,"","","","",T.mw.toFixed(2),`基价${{T.mwB.toFixed(2)}}+增项${{T.mwA.toFixed(2)}}`,TIERS[S.tier]]);
  rows.push(["汇总-4","汇总","直接工程费","合计","全屋","直接工程费合计","项",1,"","","","",T.dir.toFixed(2),"①+②+③",""]);
  rows.push(["汇总-5","汇总","工程管理费","管理费","全屋",`工程管理费(${{Q.management_fee_pct}}%)`,"项",1,"","","","",T.mgmt.toFixed(2),S.incMgmt?"已计入":"已免除",""]);
  rows.push(["汇总-6","汇总","税金","增值税","全屋",`税金(${{Q.tax_pct}}%)`,"项",1,"","","","",T.tax.toFixed(2),S.incTax?"已计入":"已免除",""]);
  rows.push(["汇总-7","汇总","含税总造价","总预算","全屋","含税工程总预算","项",1,"","","","",T.grand.toFixed(2),`单方造价 ${{T.m2.toFixed(2)}} 元/㎡`,Q.city]);
  const blob=new Blob(["\\uFEFF"+rows.map(r=>r.map(csvCell).join(",")).join("\\r\\n")],{{type:"text/csv;charset=utf-8;"}});
  const a=document.createElement("a");a.href=URL.createObjectURL(blob);a.download=`${{Q.variant_id}}_上海调整后报价单_${{S.tier}}.csv`;a.click();URL.revokeObjectURL(a.href);
}}
function renderAll(){{renderLinesTable();refreshSummaryAndSecondary();}}
renderAll();
</script></body></html>
"""
    html_path.write_text(doc, encoding="utf-8")
    return html_path
