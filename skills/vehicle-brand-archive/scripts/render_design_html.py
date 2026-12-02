"""Build an offline, single-file design research report from a normalized payload."""

from collections import defaultdict
from html import escape
import json
import re
from urllib.parse import quote, urlsplit


def _text(value):
    return escape(str(value if value is not None else ""), quote=True)


def _json(value):
    return (json.dumps(value, ensure_ascii=False, separators=(",", ":"))
            .replace("&", r"\u0026").replace("<", r"\u003c").replace(">", r"\u003e")
            .replace("\u2028", r"\u2028").replace("\u2029", r"\u2029"))


def _url(value):
    if not isinstance(value, str) or re.search(r"[\x00-\x20\\]", value):
        return ""
    try:
        parsed = urlsplit(value)
        if parsed.scheme in ("http", "https") and parsed.hostname:
            return value
    except ValueError:
        pass
    return ""


def _external(url, label):
    url = _url(url)
    if not url:
        return ""
    return f'<a class="external" target="_blank" rel="noopener noreferrer" href="{_text(url)}">{_text(label)}</a>'


def _refs(ids):
    if not ids:
        return '<span class="muted">本项未列来源记录</span>'
    return ' '.join(
        f'<a class="ref" href="#record={quote(str(item), safe="")}">{_text(item)}</a>'
        for item in ids
    )


def _keywords(words):
    return '<ul class="words">' + ''.join(f'<li>{_text(x)}</li>' for x in words) + '</ul>'


def _colour_hex(value):
    return value if isinstance(value, str) and re.fullmatch(r"#[A-Fa-f0-9]{6}", value) else "#777777"


def _photo(sample):
    src = sample.get("image") or ""
    # Only display embedded JPEG data. External or active image formats break the offline contract.
    is_jpeg = re.fullmatch(r"data:image/jpeg;base64,[A-Za-z0-9+/]+={0,2}", src) if isinstance(src, str) else None
    model = _text(sample.get("model") or sample.get("record_id"))
    linkage = {
        "exact": "图片直接对应记录",
        "family": "车系或世代代表图，具体配置待核对",
        "corroborated": "车型身份经其他资料核对",
    }.get(sample.get("link_scope"), "图像关联层级未列")
    identity = _text(sample.get("identity_note") or "")
    identity = _text(linkage) + (f"。{identity}" if identity else "")
    valid = int(sample["valid"])
    colours = sample["colours"]
    bars = ''.join(
        f'<span style="flex:{int(c["count"])};background:{_colour_hex(c["hex"])}"></span>'
        for c in colours if c["count"] > 0
    )
    legend = ''.join(
        f'<li><span class="swatch" style="background:{_colour_hex(c["hex"])}"></span>'
        f'<span>{_text(c["name"])}</span><span class="quantity">{int(c["count"]):,} 点</span>'
        f'<strong>{float(c["pct"]):.1f}%</strong></li>'
        for c in colours
    )
    grid_data = {"grid": sample["grid"], "colours": {c["code"]: _colour_hex(c["hex"]) for c in colours}}
    if is_jpeg:
        picture = f'''<figure><div class="photostage"><img src="{src}" alt="{model}，{_text(sample.get("view"))}"
 loading="lazy" decoding="async"><canvas hidden aria-hidden="true"></canvas></div>
 <script type="application/json" class="maskdata">{_json(grid_data)}</script>
 <figcaption><label><input type="checkbox" class="point-toggle"> 显示有效取样点</label>
 <span>{int(sample["cols"])} 列 × {int(sample["rows"])} 行</span></figcaption></figure>'''
    else:
        picture = '<p class="empty">本样本没有可离线显示的照片。</p>'
    sources = [_refs([sample["record_id"]])]
    for key, label in (("source_url", "照片出处"), ("identity_source_url", "车型核对出处"), ("rights_url", "许可原文"), ("license_url", "许可原文")):
        link = _external(sample.get(key), label)
        if link and link not in sources:
            sources.append(link)
    return f'''<article class="photo"><div>{picture}</div><div class="photo-text">
 <p class="minor">{_text(sample.get("id"))}　{_text(sample.get("view"))}</p><h4>{model}</h4>
 <p>{_text(sample.get("observation"))}</p><div class="bar" aria-hidden="true">{bars}</div>
 <ul class="legend">{legend}</ul><p class="minor">共 {valid:,} 个有效网格点</p>
 <p class="credit">{identity}<br>图像署名　{_text(sample.get("credit") or "档案未载")}<br>权利记录　{_text(sample.get("rights") or "档案未载")}</p>
 <div class="refs">{' '.join(sources)}</div></div></article>'''


def _style(style, number, samples, peaks):
    if len(peaks) == 1:
        summary = f'这张样本中，最大颜色块占 {peaks[0]:.1f}%。'
    elif peaks:
        summary = f'这 {len(peaks)} 张样本中，单张照片的最大颜色块占 {min(peaks):.1f}% 至 {max(peaks):.1f}%。'
    else:
        summary = '此风格尚无可计量的照片，面积占比待补。'
    photos = ''.join(_photo(s) for s in samples)
    return f'''<section class="style" id="style-{number}">
 <div class="style-title"><h3>{_text(style["name"])}</h3>{_keywords(style.get("keywords", []))}</div>
 <p class="style-description">{_text(style.get("description"))}</p>
 <div class="pair"><div><h4>配色与部件</h4><p>{_text(style.get("colour_logic") or "未记录")}</p></div>
 <div><h4>分类边界与例外</h4><p>{_text(style.get("boundary") or "未记录")}</p></div></div>
 <p class="refs">判断依据　{_refs(style.get("evidence_ids"))}</p><p class="range">{summary}</p>{photos}</section>'''


def _statistics(entries):
    kinds = (
        ("availability", "可选配置", "分母为指定市场、时段和配置范围内的选项或车型。"),
        ("allocation", "发行配额", "分母为相应发行计划或地区分配所用的基数。"),
        ("sales", "实际销量", "分母为指定销售市场和期间的实际销量。"),
    )
    sections = []
    for kind, name, note in kinds:
        items = [s for s in entries if s["kind"] == kind]
        detail = ''.join(
            f'<li><h4>{_text(s["label"])}</h4><p class="stat"><strong>{float(s["pct"]):.1f}%</strong> '
            f'{int(s["numerator"]):,} / {int(s["denominator"]):,} {_text(s["unit"])}</p>'
            f'<p>{_text(s["scope"])}</p><div class="refs">{_refs(s.get("evidence_ids"))}</div></li>' for s in items
        )
        body = f'<ul class="stats-list">{detail}</ul>' if items else '<p class="empty">档案没有可计算此项比例的统计。</p>'
        sections.append(f'<div><h3>{name}</h3><p class="minor">{note}</p>{body}</div>')
    return ''.join(sections)


def render_html(data: dict) -> str:
    """Return a portable Chinese report, including record search and inspectable sample grids."""
    styles = data["styles"]
    records = data["records"]
    samples = data["samples"]
    brand_dna = data["brand_dna"]
    by_style = defaultdict(list)
    for sample in samples:
        by_style[sample["style_id"]].append(sample)
    style_sections, summary_rows = [], []
    for i, style in enumerate(styles, 1):
        photos = by_style[style["id"]]
        peaks = [max(float(c["pct"]) for c in p["colours"]) for p in photos if p["valid"] and p["colours"]]
        style_sections.append(_style(style, i, photos, peaks))
        if len(styles) >= 2:
            span = "暂无可计量样本"
            if peaks:
                low, high = min(peaks), max(peaks)
                span = f'{low:.1f}%' if low == high else f'{low:.1f}%–{high:.1f}%'
            words = '、'.join(_text(term) for term in style.get("keywords", []))
            summary_rows.append(
                f'<tr><th scope="row"><a href="#style-{i}">{_text(style["name"])}</a></th>'
                f'<td>{words or "待核实"}</td><td class="numeric">{len(photos):,}</td><td class="numeric">{span}</td></tr>'
            )
    style_table = ''
    if summary_rows:
        style_table = (
            '<div class="style-table"><table aria-label="风格配色样本对照"><thead><tr>'
            '<th scope="col">风格</th><th scope="col">设计关键词</th>'
            '<th scope="col" class="numeric">照片数</th><th scope="col" class="numeric">单图最大色块占比</th>'
            '</tr></thead><tbody>' + ''.join(summary_rows) + '</tbody></table></div>'
        )
    comparisons = ''.join(
        f'<article><h3>{_text(c["title"])}</h3><p>{_text(c["observation"])}</p>'
        f'<div class="refs">{_refs(c.get("evidence_ids"))}</div></article>' for c in data.get("comparisons", [])
    ) or '<p class="empty">缺少可核对的跨代对照。</p>'
    limits = ''.join(f'<li>{_text(line)}</li>' for line in data.get("limits", []))
    limits_html = f'<ul class="limits">{limits}</ul>' if limits else '<p class="empty">研究记录未另列资料缺口。</p>'
    style_options = ''.join(f'<option value="{_text(s["id"])}">{_text(s["name"])}</option>' for s in styles)
    indexed = [{
        "id": r["id"], "name": r["name"], "kind": r.get("kind"), "family": r.get("family"),
        "period": r.get("period"), "market": r.get("market"), "chassis": r.get("chassis"),
        "source_url": _url(r.get("source_url")), "style_ids": r.get("style_ids") or [],
        "reason": r.get("reason") or "", "raw": r.get("raw") or {},
        "generation": r.get("generation") or "", "publisher": r.get("publisher") or "",
    } for r in records]
    index = {"records": indexed, "styles": [[s["id"], s["name"]] for s in styles]}
    brand = _text(data["brand"])
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
 <title>{brand} 设计 DNA 与配色研究</title><style>{_CSS}</style></head><body>
 <header class="wrap"><div class="mast"><span>历史车型研究</span><span>{_text(data.get("date"))}</span></div>
 <div class="hero"><h1>{brand}<br><span>设计 DNA 与配色</span></h1>
 <div class="scope"><p>{_text(data.get("scope"))}</p><p>{len(records):,} 条档案记录<br>{len(styles):,} 种设计风格<br>{len(samples):,} 张配色样本照片</p></div></div></header>
 <nav aria-label="报告目录"><div class="wrap"><a href="#brand">品牌特征</a><a href="#evolution">设计演变</a><a href="#styles">风格与配色</a><a href="#stats">市场数据</a><a href="#index">档案索引</a><a href="#limits">研究边界</a></div></nav>
 <main class="wrap"><section id="brand" class="chapter"><h2>品牌设计 DNA</h2>
 {_keywords(brand_dna.get("keywords", []))}<p class="conclusion">{_text(brand_dna.get("conclusion"))}</p>
 <div class="refs">判断依据　{_refs(brand_dna.get("evidence_ids"))}</div></section>
 <section id="evolution" class="chapter"><h2>不同年代与车型的设计对照</h2><div class="comparisons">{comparisons}</div></section>
 <section id="styles" class="chapter"><h2>设计风格与实车配色</h2>
 {style_table}<p class="method">每张照片上的矩形网格覆盖整幅画面。每格取中心一点，各颜色的点数除以该图有效点数，近似描述这一个视角下已归类外饰的可见面积。未归类点从分母扣除。打开照片下方的取样点可核对位置，色块用于示意照片中的色调。姿态、光线和实际入选车辆都会影响结果。</p>
 {''.join(style_sections) or '<p class="empty">暂无有证据支持的风格分类。</p>'}</section>
 <section id="stats" class="chapter"><h2>可选配置、发行配额与实际销量</h2><div class="stats">{_statistics(data.get("statistics", []))}</div></section>
 <section id="index" class="chapter"><h2>全部车型与来源记录</h2><p class="minor">同一车系可对应多条市场、年款或其他来源记录。展开条目可查分类理由与原始出处。</p>
 <div class="filters"><label>检索<input id="query" type="search" placeholder="车型、代号、年代、市场、记录号或理由"></label>
 <label>设计风格<select id="filter-style"><option value="">全部风格</option>{style_options}</select></label>
 <label>归类状态<select id="filter-status"><option value="">全部状态</option><option value="assigned">已归类</option><option value="open">未归类</option></select></label></div>
 <div class="pager"><p id="result-count" role="status"></p><div><button type="button" id="prev">上一页</button> <button type="button" id="next">下一页</button></div></div>
 <div id="rows"></div><noscript>请启用浏览器 JavaScript 以检索档案和叠加取样点。</noscript></section>
 <section id="limits" class="chapter"><h2>研究边界与缺口</h2>{limits_html}</section>
 </main><script id="index-data" type="application/json">{_json(index)}</script><script>{_JS}</script></body></html>'''

_CSS = r"""
:root{color-scheme:light;--paper:#faf9f4;--ink:#172b27;--green:#184e43;--muted:#52645d;--line:#d2d8cd;--tint:#ecf0e7;--accent:#a34123;font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif}
*{box-sizing:border-box}html{scroll-padding-top:4.5rem}body{margin:0;background:var(--paper);color:var(--ink);line-height:1.65;overflow-wrap:anywhere}
.wrap{width:min(1160px,calc(100% - 4rem));margin:auto}h1,h2,h3,h4,p,figure{margin:0}h1,h2,h3,h4{line-height:1.25}a{color:var(--green);text-underline-offset:.2em}a:hover{text-decoration-thickness:2px}a:focus-visible,button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
.mast{padding:1.5rem 0 .8rem;border-bottom:1px solid var(--ink);display:flex;justify-content:space-between;gap:1rem;font-size:.86rem;font-weight:650;letter-spacing:.06em}
.hero{display:grid;grid-template-columns:2.2fr 1fr;gap:2.8rem;align-items:end;padding:3.5rem 0 3rem}.hero h1{font-size:clamp(3rem,6vw,5.6rem);letter-spacing:-.055em;line-height:1.04}.hero h1 span{font-size:.59em;letter-spacing:-.035em}.scope{border-left:2px solid var(--green);padding-left:1.4rem}.scope p+p{margin-top:.7rem;color:var(--muted);font-size:.9rem}
nav{background:var(--green);color:#fff;position:sticky;z-index:5;top:0}nav .wrap{display:flex;gap:2rem;white-space:nowrap;overflow-x:auto;scrollbar-width:thin}nav a{color:#fff;text-decoration:none;padding:.75rem 0;font-weight:650;font-size:.9rem}
.chapter{padding:2.8rem 0;border-bottom:1px solid var(--line)}h2{font-size:clamp(1.6rem,3.2vw,2.6rem);letter-spacing:-.045em;margin-bottom:1.1rem}h3{font-size:1.35rem}h4{font-size:1.06rem}.minor,.credit,.muted,.empty{color:var(--muted)}.minor,.credit,.refs{font-size:.86rem}.empty{border-left:2px solid var(--line);padding:.38rem .8rem;margin-top:.75rem}
.words,.legend,.stats-list{list-style:none;padding:0;margin:0}.words{display:flex;flex-wrap:wrap;gap:.4rem 1.2rem}.words li{font-weight:750;color:var(--green);letter-spacing:.025em;border-bottom:2px solid #9eb7a5;padding-bottom:.15rem}
.conclusion{font-size:clamp(1.15rem,2vw,1.55rem);line-height:1.7;max-width:48em;margin:1rem 0}.refs{display:flex;gap:.25rem .65rem;align-items:baseline;flex-wrap:wrap;color:var(--muted)}.ref,.external{word-break:break-word}
.comparisons{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.7rem 2.5rem}.comparisons article{padding:.85rem 0;border-top:1px solid var(--line)}.comparisons p,.pair p,.stats p{margin:.5rem 0}
.style-table{overflow-x:auto}.style-table table{border-collapse:collapse;width:100%;min-width:32rem;font-size:.93rem}.style-table td,.style-table th{border-bottom:1px solid var(--line);text-align:left;padding:.55rem .65rem}.style-table thead th{background:var(--tint);color:var(--green)}.style-table .numeric{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}.method{margin:1.2rem 0 0;background:var(--tint);border-left:3px solid var(--green);padding:.85rem 1.1rem;font-size:.95rem}
.style{padding:2.4rem 0 .7rem}.style+.style{margin-top:1.5rem;border-top:1px solid var(--ink)}.style-title{display:flex;align-items:baseline;gap:.7rem 1.8rem;flex-wrap:wrap}.style-title h3{font-size:clamp(1.55rem,2.6vw,2.2rem);letter-spacing:-.04em}.style-description{margin:.9rem 0;font-size:1.1rem;max-width:55em}.pair{display:grid;grid-template-columns:1fr 1fr;gap:.8rem 1.8rem;margin:.8rem 0}.pair h4{color:var(--green)}.pair .refs{margin-top:.5rem}.range{margin:1rem 0;font-size:1rem;color:var(--accent);font-weight:700}
.photo{border-top:1px solid var(--line);display:grid;grid-template-columns:minmax(0,1.32fr) minmax(0,1fr);gap:1.5rem;padding:1.3rem 0;align-items:start}.photostage{position:relative}.photostage img{display:block;width:100%;height:auto}.photostage canvas{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}figcaption{display:flex;justify-content:space-between;gap:.4rem;flex-wrap:wrap;background:var(--tint);padding:.42rem .7rem;font-size:.81rem;color:var(--muted)}figcaption label{color:var(--ink);cursor:pointer}input[type=checkbox]{accent-color:var(--green)}
.photo-text h4{font-size:1.25rem;margin:.25rem 0 .55rem}.photo-text .credit{margin:.7rem 0 .45rem}.bar{display:flex;width:100%;height:15px;overflow:hidden;border:1px solid #0002;margin:1rem 0 .4rem}.legend li{display:grid;grid-template-columns:.8rem 1fr auto 4.2rem;gap:.5rem;align-items:center;border-bottom:1px solid var(--line);padding:.35rem 0;font-size:.92rem}.legend strong{text-align:right}.quantity,.legend strong,.pager,.stat{font-variant-numeric:tabular-nums}.quantity{color:var(--muted);font-size:.85rem}.swatch{width:.75rem;height:.75rem;border:1px solid #0004;border-radius:50%}.photo-text>.minor{margin:.45rem 0 0}
.stats{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:1.7rem}.stats>div{border-top:1px solid var(--line);padding-top:1rem}.stats-list li{margin:1rem 0 0}.stat strong{color:var(--green);font-size:1.3rem}.filters{display:grid;grid-template-columns:2fr 1fr 1fr;gap:1rem;margin:1.35rem 0 1rem}.filters label{font-size:.82rem;font-weight:650}.filters input,.filters select{display:block;margin-top:.25rem;width:100%;border:1px solid #9aa89d;background:white;padding:.6rem .8rem;border-radius:0;font:inherit;font-size:.95rem;color:var(--ink)}.pager{display:flex;justify-content:space-between;align-items:center;gap:1rem;font-size:.85rem;margin:.75rem 0}.pager button{border:1px solid #9aa89d;background:transparent;padding:.4rem .7rem;font:inherit;color:var(--green);cursor:pointer}.pager button:disabled{opacity:.48;cursor:default}
.record{border-top:1px solid var(--line)}.record summary{cursor:pointer;padding:.65rem 0;display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr) minmax(0,.82fr);gap:.7rem;align-items:baseline;list-style:none}.record summary::-webkit-details-marker{display:none}.record summary strong:before{content:"＋";font-size:.85rem;margin-right:.5rem;color:var(--green)}.record[open]>summary strong:before{content:"－"}.record summary span{color:var(--muted);font-size:.84rem}.record-body{padding:.25rem .9rem 1rem;border-left:2px solid var(--green);margin-bottom:1rem}.record-body p{margin:.25rem 0}.record-body pre{font-family:ui-monospace,monospace;font-size:.8rem;white-space:pre-wrap;overflow-wrap:anywhere;background:var(--tint);padding:.75rem}.raw summary{display:list-item;list-style:revert;font-size:.87rem;padding:.5rem 0;color:var(--green)}.record.highlight{background:var(--tint)}.limits{padding-left:1.2rem}.limits li+li{margin-top:.45rem}
@media(max-width:760px){.wrap{width:calc(100% - 2.1rem)}.hero{padding:2rem 0;grid-template-columns:1fr;gap:1.1rem}.scope{border-left:0;padding:0}.scope p+p{line-height:1.4}nav .wrap{gap:1.35rem}.chapter{padding:1.8rem 0}.comparisons,.stats,.pair,.photo{grid-template-columns:1fr}.photo{gap:.6rem}.stats,.pair{gap:.8rem}.filters{grid-template-columns:1fr 1fr;gap:.65rem}.filters label:first-child{grid-column:1/-1}.record summary{grid-template-columns:1fr;gap:.12rem}.record summary span{padding-left:1.45rem}.pager{flex-wrap:wrap}.style{padding:1.55rem 0 .4rem}}
@media print{body{background:white}.wrap{width:100%}nav,.filters,.pager,button,figcaption label,#index{display:none}.photo,.comparisons article,.stats-list li{break-inside:avoid}.chapter{padding:1rem 0}.hero{padding:1rem 0}.photostage img{max-width:100%}}
"""

_JS = r"""
"use strict";
const index = JSON.parse(document.getElementById("index-data").textContent);
const records = index.records;
const styles = new Map(index.styles);
const units = 40;
const normal = value => String(value ?? "").normalize("NFKC").toLocaleLowerCase();
const make = (tag, value, cls) => {
  const el = document.createElement(tag);
  if (value !== undefined) el.textContent = value;
  if (cls) el.className = cls;
  return el;
};
const query = document.getElementById("query"), styleFilter = document.getElementById("filter-style"), statusFilter = document.getElementById("filter-status");
const recordSource = new Map(records.map(r => [String(r.id), r]));
const searchText = records.map(r => normal([r.id, r.name, r.kind, r.family, r.generation, r.publisher, r.period, r.market, r.chassis, r.reason, ...r.style_ids.map(i => styles.get(i) || i)].filter(Boolean).join(" ")));
let page = 0, selected = "", hits = [];
function matched() {
  const terms = normal(query.value.trim()).split(/\s+/).filter(Boolean);
  return records.filter((r,i) => terms.every(term=>searchText[i].includes(term)) &&
    (!styleFilter.value || r.style_ids.some(id => String(id)===styleFilter.value)) &&
    (!statusFilter.value || (statusFilter.value === "assigned" ? r.style_ids.length > 0 : r.style_ids.length === 0)));
}
function rowText(node, label, value) {
  if (!value) return;
  const p = make("p");p.append(make("b",label+"　"),document.createTextNode(String(value)));node.append(p);
}
function recordDetail(record, wrapper) {
  const body = make("div", undefined, "record-body");
  rowText(body,"记录号",record.id);
  rowText(body,"资料类型",record.kind);
  rowText(body,"车系与世代",[record.family,record.generation,record.chassis].filter(Boolean).join(" · "));
  rowText(body,"时间与市场",[record.period,record.market].filter(Boolean).join(" · "));
  rowText(body,"归类",record.style_ids.map(id=>styles.get(id)||id).join("、") || "未归类");
  rowText(body,"依据",record.reason || "档案未列具体理由");
  rowText(body,"发布者",record.publisher);
  if (record.source_url) {
    const a = make("a","原始出处","external");a.href=record.source_url;a.target="_blank";a.rel="noopener noreferrer";body.append(a);
  } else {
    body.append(make("p","此记录未提供可打开的原始网址。","minor"));
  }
  if (record.raw && typeof record.raw === "object" && Object.keys(record.raw).length) {
    const raw = make("details",undefined,"raw");raw.append(make("summary","原始字段"));
    raw.addEventListener("toggle",()=>{if(raw.open && !raw.querySelector("pre"))raw.append(make("pre",JSON.stringify(record.raw,null,2)));});body.append(raw);
  }
  wrapper.append(body);
}
function drawIndex() {
  const rows=document.getElementById("rows"),start=page*units,visible=hits.slice(start,start+units),fragment=document.createDocumentFragment();
  document.getElementById("result-count").textContent=hits.length ? (hits.length.toLocaleString()+" 条匹配记录 · 当前 "+(start+1)+"–"+(start+visible.length)) : "未找到匹配记录";
  document.getElementById("prev").disabled=page===0;
  document.getElementById("next").disabled=start+units>=hits.length;
  let focus=null;
  for (const r of visible) {
    const el=make("details",undefined,"record"),head=make("summary");
    head.append(make("strong",r.name || r.id),make("span",[r.period,r.market].filter(Boolean).join(" · ") || r.id),make("span",r.style_ids.map(id=>styles.get(id) || id).join("、") || "未归类"));
    el.append(head);
    el.addEventListener("toggle",()=>{if(el.open && !el.querySelector(".record-body"))recordDetail(r,el);});
    if (selected===String(r.id)){el.open=true;el.classList.add("highlight");recordDetail(r,el);focus=el;}
    fragment.append(el);
  }
  rows.replaceChildren(fragment);
  if(focus)requestAnimationFrame(()=>focus.scrollIntoView({block:"start"}));
}
function resetSearch(){selected="";page=0;hits=matched();drawIndex();}
function route() {
  if (!location.hash.startsWith("#record="))return;
  let id;
  try{id=decodeURIComponent(location.hash.slice(8));}catch{return;}
  if (!recordSource.has(id))return;
  query.value="";styleFilter.value="";statusFilter.value="";selected=id;hits=records;page=Math.floor(hits.indexOf(recordSource.get(id))/units);drawIndex();
}
query.addEventListener("input",resetSearch);styleFilter.addEventListener("change",resetSearch);statusFilter.addEventListener("change",resetSearch);
for (const [btn,delta] of [["prev",-1],["next",1]])document.getElementById(btn).addEventListener("click",()=>{selected="";page+=delta;drawIndex();document.querySelector(".pager").scrollIntoView({block:"start"});});
document.addEventListener("click",ev=>{
  const link=ev.target.closest("a.ref");
  if(link && link.hash===location.hash){ev.preventDefault();route();}
});
window.addEventListener("hashchange",route);hits=records;drawIndex();route();
function repaint(figure) {
  const canvas=figure.querySelector("canvas"),im=figure.querySelector("img");
  if(canvas.hidden||!im.complete||!im.naturalWidth)return;
  const w=im.clientWidth,h=im.clientHeight;if(!w||!h)return;
  const d=Math.min(3,window.devicePixelRatio||1);
  canvas.width=Math.round(w*d);canvas.height=Math.round(h*d);
  const ctx=canvas.getContext("2d");if(!ctx)return;
  ctx.scale(d,d);const data=JSON.parse(figure.querySelector(".maskdata").textContent);
  const grid=data.grid,rows=grid.length,cols=grid[0]?.length||0;
  if(!cols||!rows)return;
  const radius=Math.max(.75,Math.min(4.5,.24*Math.min(w/cols,h/rows)));
  for(let r=0;r<rows;r++)for(let c=0;c<cols;c++){
    const code=grid[r][c];if(code==="."||!data.colours[code])continue;
    const x=(c+.5)*w/cols,y=(r+.5)*h/rows;
    ctx.beginPath();ctx.arc(x,y,radius,0,Math.PI*2);ctx.fillStyle=data.colours[code];ctx.fill();
    ctx.strokeStyle="#172b27";ctx.lineWidth=1.55;ctx.stroke();ctx.strokeStyle="#fff";ctx.lineWidth=.7;ctx.stroke();
  }
}
const figures=[];
document.querySelectorAll("figure").forEach(f=>{
  const toggle=f.querySelector(".point-toggle");if(!toggle)return;
  figures.push(f);
  toggle.addEventListener("change",()=>{f.querySelector("canvas").hidden=!toggle.checked;repaint(f);});
  f.querySelector("img").addEventListener("load",()=>repaint(f));
});
window.addEventListener("resize",()=>figures.forEach(repaint));
"""
