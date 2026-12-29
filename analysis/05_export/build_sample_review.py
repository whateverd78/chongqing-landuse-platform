# -*- coding: utf-8 -*-
"""T2a：生成 1800 条参考样本的 Landsat 2025 真彩色图斑 + 自包含人工核验页。

输入：../data/处理后的数据/samples/samples_reference.geojson（CLCD 2025 分层参考，非人工标注）
      Landsat_2025_重庆_30m.tif（6 波段：blue/green/red/nir/swir1/swir2）
输出：backend/app/static/samples/review.html（自包含，无外部网络依赖）
      ../data/处理后的数据/samples/review_manifest.json

重要：本页只是 T2b 的人工核验底稿；参考标签不是人工真值，必须由用户核验后导出。
"""
from __future__ import annotations

import base64
import io
import json
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
import geopandas as gpd

MAIN = Path(__file__).resolve().parents[2]
SAMPLES = MAIN.parent / "data" / "处理后的数据" / "samples" / "samples_reference.geojson"
LANDSAT = MAIN.parent / "data" / "清洗后的数据" / "Landsat" / "Landsat_2025_重庆_30m.tif"
OUT_HTML = MAIN / "backend" / "app" / "static" / "samples" / "review.html"
OUT_JSON = MAIN.parent / "data" / "处理后的数据" / "samples" / "review_manifest.json"
CHIP = 96
PAD_VALUE = -9999

CLASSES = [
    {"code": 10, "name": "耕地", "color": "#FDE9A9"},
    {"code": 20, "name": "林地", "color": "#1A9850"},
    {"code": 30, "name": "草地", "color": "#A6D96A"},
    {"code": 40, "name": "水域", "color": "#2166AC"},
    {"code": 50, "name": "建设用地", "color": "#D73027"},
    {"code": 60, "name": "未利用地", "color": "#BDBDBD"},
]


def stretch_limits(src) -> list[tuple[float, float]]:
    """用全图缩略图的 2/98 百分位作为真彩色拉伸范围；只使用有效像元。"""
    h = max(1, round(src.height / 48))
    w = max(1, round(src.width / 48))
    arr = src.read([3, 2, 1], out_shape=(3, h, w), resampling=rasterio.enums.Resampling.average).astype(np.float32)
    nodata = src.nodata
    if nodata is not None:
        arr[arr == nodata] = np.nan
    arr[arr <= -1000] = np.nan
    out = []
    for band in range(3):
        vals = arr[band][np.isfinite(arr[band])]
        lo, hi = np.percentile(vals, [2, 98]) if vals.size else (0.0, 1.0)
        out.append((float(lo), max(float(hi), float(lo) + 1.0)))
    return out


def chip_data_uri(src, lon: float, lat: float, limits) -> str | None:
    """在 lon/lat 处读取 CHIP×CHIP 的 Landsat 真彩色图斑，返回 JPEG data URI。"""
    row, col = src.index(lon, lat)
    half = CHIP // 2
    win = rasterio.windows.Window(col - half, row - half, CHIP, CHIP)
    arr = src.read([3, 2, 1], window=win, boundless=True, fill_value=PAD_VALUE).astype(np.float32)
    nodata = src.nodata
    rgba = np.zeros((CHIP, CHIP, 4), dtype=np.uint8)
    rgb = np.zeros((CHIP, CHIP, 3), dtype=np.float32)
    valid = np.ones((CHIP, CHIP), dtype=bool)
    for b in range(3):
        v = arr[b]
        valid &= np.isfinite(v) & (v > -1000)
        if nodata is not None:
            valid &= v != nodata
        lo, hi = limits[b]
        rgb[..., b] = np.clip((v - lo) / (hi - lo), 0, 1) ** 0.9
    # 无数据用中性灰，避免黑块与“未利用地”混淆
    rgb[~valid] = 0.25
    rgba[..., :3] = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)
    rgba[..., 3] = 255
    # 细十字线标出样本中心像元
    c = CHIP // 2
    rgba[c, c - 5:c + 6, :3] = [210, 35, 35]
    rgba[c - 5:c + 6, c, :3] = [210, 35, 35]
    im = Image.fromarray(rgba, "RGBA").convert("RGB")
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=78, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>T2b 样本人机核验 · 重庆土地利用</title>
<style>
:root { --ink:#1e3a5f; --muted:#61788f; --line:#d6e2ee; --bg:#f4f8fc; --card:#ffffff; --accent:#2166ac; --warn:#b45309; --ok:#15803d; --bad:#b91c1c; }
* { box-sizing:border-box; }
body { margin:0; background:linear-gradient(180deg,#eef5fc,#f8fbff 40%); color:var(--ink); font-family:"Microsoft YaHei","PingFang SC",Arial,sans-serif; }
header { background:linear-gradient(100deg,#123c68,#1d5f9c); color:#fff; padding:14px 22px; display:flex; gap:18px; align-items:center; justify-content:space-between; flex-wrap:wrap; }
header h1 { margin:0; font-size:20px; font-weight:700; letter-spacing:.3px; }
header .sub { font-size:12px; opacity:.86; margin-top:4px; }
header .right { font-size:12px; opacity:.92; text-align:right; line-height:1.6; }
main { max-width:1480px; margin:18px auto 40px; padding:0 18px; display:grid; grid-template-columns:minmax(0,1.55fr) minmax(300px,.8fr); gap:16px; align-items:start; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; box-shadow:0 0 0 3px rgba(33,102,172,.025); padding:14px 16px; }
h2 { font-size:15px; margin:0 0 10px; color:#123c68; }
h2 small { font-weight:400; color:var(--muted); font-size:12px; }
.lead { font-size:12px; color:var(--muted); line-height:1.7; margin:0 0 12px; }
.rule { background:#fff8e6; border:1px solid #f3d58a; color:#6b4a12; padding:9px 11px; border-radius:8px; font-size:12px; line-height:1.7; margin-bottom:12px; }
.progress-wrap { margin:8px 0 4px; height:10px; background:#e7eef6; border-radius:99px; overflow:hidden; }
.progress-bar { height:100%; width:0%; background:linear-gradient(90deg,#2166ac,#46a0d8); transition:width .2s; }
.stats { display:flex; gap:14px; flex-wrap:wrap; font-size:12px; color:var(--muted); margin-top:6px; }
.stats b { color:var(--ink); }
.chip-wrap { display:flex; align-items:center; justify-content:center; background:#e7edf4; border:1px solid var(--line); border-radius:8px; padding:14px; margin-bottom:12px; min-height:360px; position:relative; }
.chip-wrap img { width:336px; height:336px; image-rendering:auto; border:1px solid #7e96ad; background:#3f4852; }
.crosshair { position:absolute; pointer-events:none; width:336px; height:336px; }
.meta-grid { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:8px 16px; font-size:12px; color:var(--muted); background:#f7fbff; border:1px solid #e0eaf4; border-radius:8px; padding:10px 12px; }
.meta-grid b { color:var(--ink); font-weight:600; }
.ref-badge { display:inline-flex; align-items:center; gap:7px; padding:5px 10px; border-radius:99px; font-size:13px; font-weight:600; border:1px solid #d3e0ed; background:#f3f8fd; }
.dot { width:12px; height:12px; border-radius:50%; display:inline-block; border:1px solid rgba(0,0,0,.15); }
.class-buttons { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:8px; margin:12px 0; }
button { font-family:inherit; cursor:pointer; }
.cls-btn { text-align:left; padding:9px 10px; border:1px solid #cfdde9; border-radius:8px; background:#fff; color:var(--ink); font-size:13px; display:flex; align-items:center; gap:8px; }
.cls-btn:hover { border-color:#7ca9d2; }
.cls-btn.selected { outline:3px solid rgba(33,102,172,.16); border-color:var(--accent); background:#f2f8ff; }
.cls-btn code { margin-left:auto; font-size:11px; color:var(--muted); }
.actions { display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-top:12px; }
.btn { padding:9px 13px; border-radius:8px; border:1px solid #c8d8e7; background:#fff; color:var(--ink); font-size:13px; }
.btn.primary { background:var(--accent); border-color:var(--accent); color:#fff; font-weight:600; }
.btn.ok { background:#15803d; border-color:#15803d; color:#fff; }
.btn.warn { background:#fff8e6; border-color:#eac67a; color:#6b4a12; }
.btn:disabled { opacity:.45; cursor:not-allowed; }
select, input[type=text] { font-family:inherit; font-size:13px; padding:8px 9px; border:1px solid #c8d8e7; border-radius:8px; color:var(--ink); background:#fff; }
label.ck { font-size:12px; color:var(--muted); display:inline-flex; gap:5px; align-items:center; }
.side .card + .card { margin-top:14px; }
.legend-row { display:flex; align-items:center; gap:8px; padding:5px 0; font-size:13px; }
.legend-row small { color:var(--muted); }
.kv { font-size:12px; color:var(--muted); line-height:1.8; }
.kv b { color:var(--ink); }
.sample-id { font-size:11px; color:var(--muted); }
.side-actions { display:flex; gap:8px; flex-wrap:wrap; margin-top:10px; }
.side-actions .btn { flex:1 1 auto; }
.status { padding:5px 9px; border-radius:6px; font-size:12px; background:#fff8e6; color:#8a5a0b; border:1px solid #edd399; display:inline-block; }
.status.confirmed { background:#ecfdf3; color:#166534; border-color:#b7e4c7; }
.status.corrected { background:#fff1f2; color:#9f1239; border-color:#f5c2c7; }
.status.skipped { background:#f1f5f9; color:#475569; border-color:#cbd5e1; }
.status.pending { background:#fff8e6; color:#8a5a0b; border-color:#edd399; }
.footer-note { font-size:11px; color:#71869a; line-height:1.7; margin-top:10px; }
@media (max-width:1080px) { main { grid-template-columns:1fr; } .chip-wrap img { width:288px; height:288px; } .meta-grid { grid-template-columns:1fr; } }
</style>
</head>
<body>
<header>
  <div><h1>T2b 样本人机核验</h1><div class="sub">CLCD 2025 分层参考样本 · Landsat 2025 真彩色图斑 · 本页自包含，离线可用</div></div>
  <div class="right">样本地类：耕地 / 林地 / 草地 / 水域 / 建设用地 / 未利用地<br>参考标签不是人工真值；请逐条判定并导出</div>
</header>
<main>
  <section>
    <div class="card">
      <h2>核验进度 <small id="progressText"></small></h2>
      <div class="progress-wrap"><div class="progress-bar" id="progressBar"></div></div>
      <div class="stats" id="stats"></div>
      <div class="rule"><b>判读规则：</b>以图斑中心红十字所在像元为准；结合色调、纹理与周边判断六类之一。参考标签显示在下方，仅供参考；不要按参考标签直接点确认，若参考错误请改选正确类别。<b>已确认/已改类的记录可重新点选类别并再次点击“确认当前判定”覆盖原结果。</b></div>
      <div class="chip-wrap"><img id="chip" alt="Landsat 2025 真彩色图斑"><div class="crosshair"></div></div>
      <div class="meta-grid">
        <div>样本编号：<b id="sampleId"></b></div>
        <div>数据集划分：<b id="split"></b></div>
        <div>经度：<b id="lng"></b></div>
        <div>纬度：<b id="lat"></b></div>
        <div>参考标签（CLCD）：<b id="refLabel"></b></div>
        <div>当前判定：<b id="finalLabel"></b></div>
      </div>
      <div style="margin-top:10px"><span class="ref-badge" id="refBadge"><span class="dot" id="refDot"></span><span id="refBadgeText"></span></span> <span class="status" id="statusBadge">未核验</span></div>
      <div class="class-buttons" id="classButtons"></div>
      <div class="actions">
        <button class="btn ok" id="confirmBtn">确认当前判定</button>
        <button class="btn warn" id="skipBtn">跳过本条</button>
        <button class="btn" id="prevBtn">上一条</button>
        <button class="btn" id="nextBtn">下一条</button>
        <button class="btn" id="nextPendingBtn">下一个未核验</button>
        <span class="footer-note">快捷键：1–6 选类，Enter 确认，←/→ 切换，S 跳过。</span>
      </div>
      <div class="footer-note">图像来自 Landsat 2025 真彩色（红=红波段、绿=绿波段、蓝=蓝波段），拉伸仅用于显示；图斑为 96×96 像元（约 2.9 km）。中心红条为采样点。</div>
    </div>
  </section>
  <aside class="side">
    <div class="card">
      <h2>核验设置</h2>
      <div class="kv">核验人：<br><input type="text" id="reviewer" placeholder="请输入姓名/学号" style="width:100%;margin-top:6px"></div>
      <div class="kv" style="margin-top:10px">显示：
        <select id="filter" style="margin-left:6px"><option value="all">全部样本</option><option value="pending">仅未核验</option><option value="done">仅已核验</option><option value="confirmed">仅确认</option><option value="corrected">仅改类</option><option value="skipped">仅跳过</option></select>
      </div>
      <div class="kv" style="margin-top:8px"><label class="ck"><input type="checkbox" id="autoAdvance" checked>确认后自动跳转下一条</label></div>
      <div class="side-actions">
        <button class="btn primary" id="exportBtn">导出核验 JSON</button>
        <button class="btn" id="importBtn">导入续审</button>
      </div>
      <input type="file" id="importFile" accept=".json,application/json" style="display:none">
      <div class="footer-note">进度自动保存在浏览器 localStorage；关闭页面后重新打开可继续。导出文件需包含全部 1800 条后才作为 T2b 正式核验记录；未全部完成时导出为进度备份。</div>
    </div>
    <div class="card">
      <h2>六类图例</h2>
      <div id="legend"></div>
      <div class="footer-note">参考标签来源：CLCD 2025（武汉大学，30m，9类→项目六类）；样本为分层随机 300/类，共 1800 条（train 1260 / val 540）。</div>
    </div>
    <div class="card">
      <h2>统计</h2>
      <div class="kv" id="classStats"></div>
      <div class="footer-note">核验结果将用于替换 CLCD 参考标签，形成 T2b 人工样本；在全部 1800 条确认/改类前，不进入正式六期分类训练。</div>
    </div>
  </aside>
</main>
<script>
const CLASSES = __CLASSES__;
const DATA = __DATA__;
const META = __META__;
const STORAGE_KEY = 'cq_landuse_t2b_review_v1';
let marks = {};
let idx = 0;
let selectedClass = DATA[0].class;
let currentSampleId = null;
let filtered = DATA.map((_, i) => i);
let reviewer = '';

const $ = (id) => document.getElementById(id);
const clsByCode = Object.fromEntries(CLASSES.map(c => [c.code, c]));
const statusText = { pending: '未核验', confirmed: '已确认', corrected: '已改类', skipped: '跳过', pending_change: '待确认修改' };

function loadState() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const s = JSON.parse(raw);
      marks = s.marks || {};
      reviewer = s.reviewer || '';
      idx = Number.isInteger(s.idx) ? s.idx : 0;
      $('reviewer').value = reviewer;
    }
  } catch (e) { console.warn(e); }
}
function saveState() {
  try { localStorage.setItem(STORAGE_KEY, JSON.stringify({ marks, idx, reviewer, savedAt: new Date().toISOString() })); } catch (e) { console.warn(e); }
}
function current() { return DATA[filtered[idx] || 0]; }
function sampleIndexById(id) { return DATA.findIndex(x => x.id === id); }
function markOf(id) { return marks[id] || { status: 'pending', finalClass: null, at: null }; }
function counts() {
  const c = { pending: 0, confirmed: 0, corrected: 0, skipped: 0 };
  for (const s of DATA) { const m = markOf(s.id); c[m.status] = (c[m.status] || 0) + 1; }
  return c;
}
function buildLegend() {
  $('legend').innerHTML = CLASSES.map(c => `<div class="legend-row"><span class="dot" style="background:${c.color}"></span><span>${c.name}</span><small>${c.code}</small></div>`).join('');
}
function buildClassButtons() {
  $('classButtons').innerHTML = CLASSES.map(c => `<button class="cls-btn" data-code="${c.code}"><span class="dot" style="background:${c.color}"></span>${c.name}<code>${c.code}</code></button>`).join('');
  document.querySelectorAll('.cls-btn').forEach(btn => btn.addEventListener('click', () => { selectedClass = Number(btn.dataset.code); render(false); }));
}
function buildFilter() {
  const opt = $('filter').value;
  filtered = DATA.map((s, i) => i).filter(i => {
    const m = markOf(DATA[i].id).status;
    if (opt === 'all') return true;
    if (opt === 'done') return m === 'confirmed' || m === 'corrected';
    if (opt === 'pending') return m === 'pending';
    return m === opt;
  });
  if (idx >= filtered.length) idx = Math.max(0, filtered.length - 1);
}
function renderStats() {
  const c = counts();
  const done = c.confirmed + c.corrected;
  const reviewed = done + c.skipped;
  $('progressBar').style.width = (reviewed / DATA.length * 100).toFixed(2) + '%';
  $('progressText').textContent = `已处理 ${reviewed} / ${DATA.length}；已确认 ${done}；跳过 ${c.skipped}；未核验 ${c.pending}`;
  $('stats').innerHTML = `<span>已确认 <b>${c.confirmed}</b></span><span>已改类 <b>${c.corrected}</b></span><span>跳过 <b>${c.skipped}</b></span><span>未核验 <b>${c.pending}</b></span>`;
  const rows = CLASSES.map(c2 => {
    const accepted = DATA.filter(s => markOf(s.id).status === 'confirmed' && s.class === c2.code).length;
    const corrected = DATA.filter(s => markOf(s.id).status === 'corrected' && markOf(s.id).finalClass === c2.code).length;
    return `${c2.name}：最终提交 ${accepted + corrected}（确认 ${accepted}，改入 ${corrected}）`;
  });
  $('classStats').innerHTML = rows.join('<br>');
}
function render(resetSelection = true) {
  if (!filtered.length) {
    $('chip').src = ''; $('chip').alt = '无匹配样本';
    ['sampleId','split','lng','lat','refLabel','finalLabel','refBadgeText','progressText'].forEach(id => $(id).textContent = '—');
    $('statusBadge').textContent = '无匹配样本'; $('statusBadge').className = 'status pending';
    $('prevBtn').disabled = $('nextBtn').disabled = $('confirmBtn').disabled = $('skipBtn').disabled = true;
    renderStats(); return;
  }
  $('prevBtn').disabled = $('nextBtn').disabled = $('confirmBtn').disabled = $('skipBtn').disabled = false;
  const s = current();
  const m = markOf(s.id);
  // 仅在切换到新样本时初始化选择；用户点类按钮时不能把选择重置回参考标签/旧判定。
  if (resetSelection || s.id !== currentSampleId) {
    currentSampleId = s.id;
    selectedClass = m.finalClass || s.class;
  }
  $('chip').src = s.chip;
  $('sampleId').textContent = `${s.id}（${idx + 1} / ${filtered.length}）`;
  $('split').textContent = s.split;
  $('lng').textContent = Number(s.lng).toFixed(6);
  $('lat').textContent = Number(s.lat).toFixed(6);
  const ref = clsByCode[s.class];
  $('refLabel').textContent = `${ref.name}（${ref.code}）`;
  const fin = clsByCode[selectedClass] || ref;
  $('finalLabel').textContent = `${fin.name}（${fin.code}）`;
  $('refDot').style.background = ref.color;
  $('refBadgeText').textContent = `参考标签：${ref.name}`;
  let status = m.status || 'pending';
  if (m.finalClass && selectedClass !== m.finalClass) status = 'pending_change';
  $('statusBadge').textContent = statusText[status] || '未核验';
  $('statusBadge').className = 'status ' + (status === 'pending_change' ? 'pending' : status);
  document.querySelectorAll('.cls-btn').forEach(btn => btn.classList.toggle('selected', Number(btn.dataset.code) === selectedClass));
  renderStats();
}
function confirmCurrent() {
  const s = current();
  const st = selectedClass === s.class ? 'confirmed' : 'corrected';
  marks[s.id] = { status: st, finalClass: selectedClass, at: new Date().toISOString() };
  saveState();
  if ($('autoAdvance').checked) { const next = filtered.findIndex((i, j) => j > idx && markOf(DATA[i].id).status === 'pending'); if (next >= 0) idx = next; else if (idx < filtered.length - 1) idx++; }
  render();
}
function skipCurrent() {
  const s = current(); marks[s.id] = { status: 'skipped', finalClass: null, at: new Date().toISOString() };
  saveState();
  const next = filtered.findIndex((i, j) => j > idx && markOf(DATA[i].id).status === 'pending');
  if (next >= 0) idx = next; else if (idx < filtered.length - 1) idx++;
  render();
}
function go(delta) { idx = Math.max(0, Math.min(filtered.length - 1, idx + delta)); render(); }
function nextPending() { const p = filtered.findIndex((i, j) => j >= idx && markOf(DATA[i].id).status === 'pending'); if (p >= 0) { idx = p; render(); } else alert('当前筛选下没有未核验样本。'); }
function exportJSON() {
  const c = counts();
  const payload = {
    kind: 'T2b-human-review',
    exported_at: new Date().toISOString(),
    reviewer: $('reviewer').value.trim(),
    total: DATA.length,
    reviewed: c.confirmed + c.corrected + c.skipped,
    accepted: c.confirmed, corrected: c.corrected, skipped: c.skipped, pending: c.pending,
    complete: c.pending === 0 && c.skipped === 0,
    source: META.source,
    samples: DATA.map(s => {
      const m = markOf(s.id);
      return { id: s.id, reference_class: s.class, final_class: m.finalClass, status: m.status, split: s.split, lng: s.lng, lat: s.lat, reviewed_at: m.at };
    })
  };
  if (!payload.reviewer) { alert('请先填写核验人姓名/学号，再导出。'); $('reviewer').focus(); return; }
  if (c.pending > 0 || c.skipped > 0) {
    if (!confirm(`当前还有未核验 ${c.pending} 条、跳过 ${c.skipped} 条。现在导出的只是进度备份，不是完整 T2b 记录。继续导出？`)) return;
  }
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob);
  a.download = `T2b_review_${new Date().toISOString().slice(0,10)}.json`;
  document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(a.href);
}
function importJSON(file) {
  const r = new FileReader();
  r.onload = () => {
    try {
      const j = JSON.parse(r.result);
      if (!j || !Array.isArray(j.samples)) throw new Error('格式不正确：缺少 samples');
      const newMarks = {};
      for (const row of j.samples) if (row && row.id && row.status) newMarks[row.id] = { status: row.status, finalClass: row.final_class ?? null, at: row.reviewed_at || null };
      marks = newMarks; if (j.reviewer) $('reviewer').value = j.reviewer;
      saveState(); buildFilter(); idx = 0; render(); alert('已导入核验进度：' + Object.keys(marks).length + ' 条');
    } catch (e) { alert('导入失败：' + e.message); }
  };
  r.readAsText(file, 'utf-8');
}
function bind() {
  $('confirmBtn').onclick = confirmCurrent;
  $('skipBtn').onclick = skipCurrent;
  $('prevBtn').onclick = () => go(-1);
  $('nextBtn').onclick = () => go(1);
  $('nextPendingBtn').onclick = nextPending;
  $('exportBtn').onclick = exportJSON;
  $('importBtn').onclick = () => $('importFile').click();
  $('importFile').onchange = (e) => { const f = e.target.files[0]; if (f) importJSON(f); e.target.value = ''; };
  $('filter').onchange = () => { buildFilter(); idx = 0; render(); };
  $('reviewer').oninput = () => { reviewer = $('reviewer').value; saveState(); };
  document.addEventListener('keydown', (e) => {
    if (e.target && ['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName)) return;
    if (e.key >= '1' && e.key <= '6') { selectedClass = CLASSES[Number(e.key)-1].code; render(); }
    else if (e.key === 'Enter') { e.preventDefault(); confirmCurrent(); }
    else if (e.key === 'ArrowLeft') { e.preventDefault(); go(-1); }
    else if (e.key === 'ArrowRight') { e.preventDefault(); go(1); }
    else if (e.key.toLowerCase() === 's') { e.preventDefault(); skipCurrent(); }
  });
}
loadState(); buildLegend(); buildClassButtons(); buildFilter(); bind(); render();
</script>
</body>
</html>
"""


def main() -> None:
    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    gdf = gpd.read_file(SAMPLES).to_crs("EPSG:4490")
    with rasterio.open(LANDSAT) as src:
        limits = stretch_limits(src)
        print("stretch limits", limits)
        rows = []
        sizes = 0
        for i, r in enumerate(gdf.to_dict("records"), start=1):
            chip = chip_data_uri(src, float(r["lng"]), float(r["lat"]), limits)
            if not chip:
                raise SystemExit(f"样本 {i} 无法生成图斑")
            sizes += len(chip)
            rows.append({
                "id": str(r.get("id") or f"S{i:04d}"),
                "epoch": int(r["epoch"]),
                "class": int(r["class"]),
                "split": str(r["split"]),
                "lng": round(float(r["lng"]), 6),
                "lat": round(float(r["lat"]), 6),
                "source": str(r["source"]),
                "chip": chip,
            })
    meta = {
        "title": "T2b 样本人机核验",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": "CLCD 2025 分层随机参考样本（非人工标注）+ Landsat 2025 30m 真彩色",
        "count": len(rows),
        "chip_px": CHIP,
    }
    html = HTML_TEMPLATE.replace("__CLASSES__", json.dumps(CLASSES, ensure_ascii=False))
    html = html.replace("__DATA__", json.dumps(rows, ensure_ascii=False, separators=(",", ":")))
    html = html.replace("__META__", json.dumps(meta, ensure_ascii=False))
    OUT_HTML.write_text(html, encoding="utf-8")
    OUT_JSON.write_text(json.dumps({**meta, "samples": [{k: v for k, v in r.items() if k != "chip"} for r in rows]}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("wrote", OUT_HTML, OUT_HTML.stat().st_size, "bytes; samples", len(rows), "chips bytes", sizes)


if __name__ == "__main__":
    main()
