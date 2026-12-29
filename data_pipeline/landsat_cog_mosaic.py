# -*- coding: utf-8 -*-
"""只读取重庆范围的 Landsat COG 分块 → 按年镶嵌 → 按重庆边界裁剪。

数据源：Microsoft Planetary Computer STAC（landsat-c2-l2，免账号）。
输入：原始数据/影像/Landsat候选场景.csv 中 ★首选 的 125 个场景（2000–2025，5 年间隔）
输出：清洗后的数据/Landsat/Landsat_{year}_重庆_30m.tif（6 波段 int16，反射率×10000）
      + Landsat_{year}_valid_count.tif（参与合成的有效场景数，uint8）
地面反射率：SR = DN * 0.0000275 - 0.2（输出时 ×10000 存 int16，nodata=-9999）
云掩膜：QA_PIXEL 的 bit0–5（fill/dilated cloud/cirrus/cloud/cloud shadow/snow）

用法：
  python code\data_pipeline\landsat_cog_mosaic.py
  python code\data_pipeline\landsat_cog_mosaic.py --years 2000,2005,2010,2015,2020,2025
进度：清洗后的数据/Landsat/Landsat进度.json 与 Landsat进度.log
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests
import tifffile
import rasterio
import geopandas as gpd
from shapely.geometry import box
from rasterio.windows import Window, from_bounds
from rasterio.windows import transform as window_transform
from rasterio.warp import reproject, Resampling, transform_bounds
from rasterio.features import geometry_mask
from rasterio.transform import Affine

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

SCRIPT = Path(__file__).resolve()
DATA_ROOT = SCRIPT.parents[2] / "data"              # .../data
RAW = DATA_ROOT / "原始数据"
CLEAN = DATA_ROOT / "清洗后的数据"
OUT = CLEAN / "Landsat"
PARTS = OUT / ".parts"
CANDIDATES = RAW / "影像" / "Landsat候选场景.csv"
BOUNDARY = CLEAN / "行政边界" / "重庆市行政边界.geojson"
DEM = CLEAN / "DEM" / "重庆市_DEM_30m.tif"
STATUS_JSON = OUT / "Landsat进度.json"
STATUS_LOG = OUT / "Landsat进度.log"

STAC_ROOT = "https://planetarycomputer.microsoft.com/api/stac/v1"
COLLECTION = "landsat-c2-l2"
ITEMS_URL = f"{STAC_ROOT}/collections/{COLLECTION}/items"
ITEM_URL = f"{STAC_ROOT}/collections/{COLLECTION}/items/{{sid}}"
SIGN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/sign"
BBOX = "105.2872,28.1641,110.1904,32.2120"
BANDS = [("blue", "blue"), ("green", "green"), ("red", "red"),
         ("nir08", "nir"), ("swir16", "swir1"), ("swir22", "swir2")]
QA_BAND = "qa_pixel"
YEARS = [2000, 2005, 2010, 2015, 2020, 2025]
SR_SCALE, SR_OFFSET = 0.0000275, -0.2
NODATA = -9999
TILE = 256
CHUNK_MAX_BYTES = 8 * 1024 * 1024
TIMEOUT = 180
WORKERS = 16

with rasterio.open(DEM) as _s:
    TARGET_TRANSFORM = _s.transform
    TARGET_SHAPE = (_s.height, _s.width)
    TARGET_CRS = _s.crs

_TLS = threading.local()
_BYTES = {"n": 0}
_BYTES_LOCK = threading.Lock()
POOL = ThreadPoolExecutor(max_workers=WORKERS, thread_name_prefix="tile")

S0 = time.time()
STATE: dict = {"status": "starting", "message": ""}


def log(msg: str) -> None:
    print(msg, flush=True)
    STATUS_LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(STATUS_LOG, "a", encoding="utf-8") as f:
        f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg + "\n")


def status(**kw) -> None:
    STATE.update(kw)
    STATE["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    STATE["elapsed_min"] = round((time.time() - S0) / 60, 1)
    STATE["bytes_downloaded_mb"] = round(_BYTES["n"] / 1048576, 1)
    tmp = STATUS_JSON.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(STATE, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(STATUS_JSON)


def add_bytes(n: int) -> None:
    with _BYTES_LOCK:
        _BYTES["n"] += n


def sess() -> requests.Session:
    s = getattr(_TLS, "s", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0 (cq-landuse-research)"})
        _TLS.s = s
    return s


def http_get(url: str, params=None, tries: int = 5, timeout: int = TIMEOUT):
    last = None
    for i in range(tries):
        try:
            r = sess().get(url, params=params, timeout=timeout)
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}"
        except Exception as e:  # noqa: BLE001
            last = f"{type(e).__name__}: {e}"
        time.sleep(2 + 2 * i)
    raise RuntimeError(f"GET 失败 {url[:80]} :: {last}")


def sign(href: str) -> str:
    r = http_get(SIGN_URL, params={"href": href})
    return r.json()["href"]


def http_range(url: str, start: int, end: int, tries: int = 5) -> bytes:
    for i in range(tries):
        try:
            r = sess().get(url, headers={"Range": f"bytes={start}-{end}"}, timeout=TIMEOUT)
            if r.status_code == 206 and len(r.content) == end - start + 1:
                add_bytes(len(r.content))
                return r.content
            if r.status_code == 200 and len(r.content) >= end + 1:
                data = r.content[start:end + 1]
                add_bytes(len(data))
                return data
        except Exception:  # noqa: BLE001
            pass
        time.sleep(2 + 2 * i)
    raise RuntimeError(f"Range 失败 {url[:80]} {start}-{end}")


class HttpFile:
    """tifffile 用的 HTTP Range 文件对象。"""

    def __init__(self, url: str):
        self.url = url
        self.pos = 0
        r = sess().head(url, timeout=60)
        r.raise_for_status()
        self.size = int(r.headers.get("content-length"))

    def seek(self, off, whence=0):
        if whence == 0:
            self.pos = off
        elif whence == 1:
            self.pos += off
        elif whence == 2:
            self.pos = self.size + off
        return self.pos

    def tell(self):
        return self.pos

    def read(self, n=-1):
        if self.pos >= self.size:
            return b""
        end = self.size - 1 if (n is None or n < 0) else min(self.size - 1, self.pos + n - 1)
        data = http_range(self.url, self.pos, end)
        self.pos += len(data)
        return data

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def prepare_info(item: dict, geom) -> dict | None:
    """计算场景与重庆边界相交的 COG 分块列表与窗口。"""
    pr = item["properties"]
    epsg = int(pr["proj:epsg"])
    tr = list(pr["proj:transform"])
    H, W = int(pr["proj:shape"][0]), int(pr["proj:shape"][1])
    x0, y0, rx, ry = tr[2], tr[5], abs(tr[0]), abs(tr[4])
    gs = gpd.GeoSeries([geom], crs="EPSG:4490").to_crs(f"EPSG:{epsg}").iloc[0]
    bx = gs.bounds
    minx, maxx = max(bx[0], x0), min(bx[2], x0 + W * rx)
    miny, maxy = max(bx[1], y0 - H * ry), min(bx[3], y0)
    if minx >= maxx or miny >= maxy:
        return None
    c0, c1 = max(0, int((minx - x0) // rx)), min(W - 1, int((maxx - x0) // rx))
    r0, r1 = max(0, int((y0 - maxy) // ry)), min(H - 1, int((y0 - miny) // ry))
    if c1 < c0 or r1 < r0:
        return None
    tc_total = math.ceil(W / TILE)
    tiles = []
    for ti in range(r0 // TILE, r1 // TILE + 1):
        for tj in range(c0 // TILE, c1 // TILE + 1):
            xa = x0 + tj * TILE * rx
            xb = xa + TILE * rx
            ya = y0 - ti * TILE * ry
            yb = ya - TILE * ry
            if box(xa, yb, xb, ya).intersects(gs):
                tiles.append((ti, tj, ti * tc_total + tj))
    if not tiles:
        return None
    tr0 = min(t[0] for t in tiles)
    tr1 = max(t[0] for t in tiles)
    tc0 = min(t[1] for t in tiles)
    tc1 = max(t[1] for t in tiles)
    win_shape = ((tr1 - tr0 + 1) * TILE, (tc1 - tc0 + 1) * TILE)
    wt = Affine.translation(x0 + tc0 * TILE * rx, y0 - tr0 * TILE * ry) * Affine.scale(rx, -ry)
    return {"epsg": epsg, "tiles": tiles, "tr0": tr0, "tc0": tc0,
            "win_shape": win_shape, "win_transform": wt}


def fetch_window(item: dict, band: str, info: dict) -> np.ndarray:
    """远程读取一个场景某波段、覆盖重庆的 COG 分块，返回窗口数组。"""
    asset = item["assets"][band]
    url = sign(asset["href"])
    f = HttpFile(url)
    tf = tifffile.TiffFile(f)
    try:
        page = tf.pages[0]
        offsets = np.asarray(page.dataoffsets, dtype=np.int64)
        counts = np.asarray(page.databytecounts, dtype=np.int64)
        tl, tw = int(page.tilelength), int(page.tilewidth)
        sel = sorted(info["tiles"], key=lambda t: int(offsets[t[2]]))
        chunks = []
        cur_items = []
        cur_start = cur_end = None
        for ti, tj, idx in sel:
            off, cnt = int(offsets[idx]), int(counts[idx])
            if cnt <= 0:
                continue
            if cur_start is None:
                cur_start, cur_end = off, off + cnt
                cur_items = [(ti, tj, idx, off, cnt)]
            elif off <= cur_end + 65536 and (off + cnt - cur_start) <= CHUNK_MAX_BYTES:
                cur_items.append((ti, tj, idx, off, cnt))
                cur_end = max(cur_end, off + cnt)
            else:
                chunks.append((cur_start, cur_end, cur_items))
                cur_start, cur_end = off, off + cnt
                cur_items = [(ti, tj, idx, off, cnt)]
        if cur_start is not None:
            chunks.append((cur_start, cur_end, cur_items))
        if not chunks:
            return np.zeros(info["win_shape"], dtype=page.dtype)

        def _fetch(ch):
            return http_range(url, ch[0], ch[1] - 1)

        bufs = list(POOL.map(_fetch, chunks))
        win = np.zeros(info["win_shape"], dtype=np.dtype(page.dtype))
        for (cur_start, _, items), buf in zip(chunks, bufs):
            for ti, tj, idx, off, cnt in items:
                data = buf[off - cur_start: off - cur_start + cnt]
                seg = page.decode(data, idx)
                arr = np.asarray(seg[0]).reshape(-1)
                arr = arr[: tl * tw].reshape(tl, tw)
                rr = (ti - info["tr0"]) * tl
                cc = (tj - info["tc0"]) * tw
                he = min(tl, info["win_shape"][0] - rr)
                we = min(tw, info["win_shape"][1] - cc)
                win[rr:rr + he, cc:cc + we] = arr[:he, :we]
        return win
    finally:
        try:
            tf.close()
        except Exception:  # noqa: BLE001
            pass


def accumulate(band_win, valid_win, info, sum_arr, cnt_arr, inside) -> None:
    """把场景窗口 warp 到目标网格并累加到 sum/cnt。"""
    h, w = band_win.shape
    wt = info["win_transform"]
    x0, y0, rx, ry = wt.c, wt.f, abs(wt.a), abs(wt.e)
    left, right = x0, x0 + w * rx
    top, bottom = y0, y0 - h * ry
    src_crs = f"EPSG:{info['epsg']}"
    dl, db, dr, dt = transform_bounds(src_crs, TARGET_CRS, left, bottom, right, top, densify_pts=21)
    win = from_bounds(dl, db, dr, dt, transform=TARGET_TRANSFORM)
    c0 = max(0, int(math.floor(win.col_off)))
    r0 = max(0, int(math.floor(win.row_off)))
    c1 = min(TARGET_SHAPE[1], int(math.ceil(win.col_off + win.width)))
    r1 = min(TARGET_SHAPE[0], int(math.ceil(win.row_off + win.height)))
    if c1 <= c0 or r1 <= r0:
        return
    dh, dw = r1 - r0, c1 - c0
    dst_transform = window_transform(Window(c0, r0, dw, dh), TARGET_TRANSFORM)
    dst_data = np.zeros((dh, dw), dtype=np.uint16)
    dst_valid = np.zeros((dh, dw), dtype=np.uint8)
    reproject(source=band_win.astype(np.uint16), destination=dst_data,
              src_transform=wt, src_crs=src_crs,
              dst_transform=dst_transform, dst_crs=TARGET_CRS,
              src_nodata=0, dst_nodata=0, resampling=Resampling.nearest)
    reproject(source=valid_win.astype(np.uint8), destination=dst_valid,
              src_transform=wt, src_crs=src_crs,
              dst_transform=dst_transform, dst_crs=TARGET_CRS,
              src_nodata=0, dst_nodata=0, resampling=Resampling.nearest)
    m = dst_valid.astype(bool) & inside[r0:r1, c0:c1] & (dst_data != 0)
    if not m.any():
        return
    sum_arr[r0:r1, c0:c1][m] += dst_data[m].astype(np.int32)
    cnt_arr[r0:r1, c0:c1][m] += 1


def write_part(path: Path, arr: np.ndarray, dtype, nodata) -> None:
    profile = dict(driver="GTiff", height=TARGET_SHAPE[0], width=TARGET_SHAPE[1], count=1,
                   dtype=dtype, crs=TARGET_CRS, transform=TARGET_TRANSFORM, nodata=nodata,
                   compress="deflate", tiled=True, blockxsize=256, blockysize=256, bigtiff="IF_SAFER")
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr, 1)


def get_year_items(year: int, selected: list[str]) -> dict:
    params = {"bbox": BBOX, "datetime": f"{year}-01-01T00:00:00Z/{year}-12-31T23:59:59Z", "limit": 1000}
    idx = {}
    r = http_get(ITEMS_URL, params=params)
    d = r.json()
    for f in d.get("features", []):
        idx[f["id"]] = f
    nxt = [l["href"] for l in d.get("links", []) if l.get("rel") == "next"]
    while nxt:
        d = http_get(nxt[0]).json()
        for f in d.get("features", []):
            idx[f["id"]] = f
        nxt = [l["href"] for l in d.get("links", []) if l.get("rel") == "next"]
        if len(idx) > 5000:
            break
    for sid in selected:
        if sid not in idx:
            try:
                idx[sid] = http_get(ITEM_URL.format(sid=sid)).json()
            except Exception:  # noqa: BLE001
                log(f"  [WARN] 取场景 {sid} 失败，跳过")
    return idx


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", default=",".join(str(y) for y in YEARS))
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    years = [int(x) for x in args.years.split(",") if x.strip()]
    OUT.mkdir(parents=True, exist_ok=True)
    PARTS.mkdir(parents=True, exist_ok=True)
    status(status="starting")

    boundary = gpd.read_file(BOUNDARY)
    geom = boundary.geometry.union_all()
    inside = geometry_mask([geom], out_shape=TARGET_SHAPE, transform=TARGET_TRANSFORM, invert=True)
    log(f"[开始] 目标网格 {TARGET_SHAPE} {TARGET_CRS}；年 = {years}")

    rows = list(__import__("csv").DictReader(open(CANDIDATES, encoding="utf-8-sig")))
    sel = {y: [] for y in years}
    for r in rows:
        if r.get("recommended") and int(r["year"]) in sel:
            sel[int(r["year"])].append(r["scene_id"])

    for year in years:
        final = OUT / f"Landsat_{year}_重庆_30m.tif"
        if final.exists() and final.stat().st_size > 0 and not args.force:
            log(f"==== {year} 已存在，跳过：{final.name}")
            continue
        ids = sel.get(year, [])
        status(status="running", year=year, phase="query-items", scene_i=0, scene_n=len(ids))
        log(f"==== 年份 {year}：{len(ids)} 个★首选场景")
        idx = get_year_items(year, ids)
        scenes = []
        for k, sid in enumerate(ids, 1):
            it = idx.get(sid)
            if not it:
                continue
            info = prepare_info(it, geom)
            if info is None:
                log(f"  [跳过] {sid} 与重庆边界无交集")
                continue
            try:
                qa = fetch_window(it, QA_BAND, info)
                valid = (qa & 0b111111) == 0
                scenes.append({"sid": sid, "item": it, "info": info, "valid": valid})
                status(phase="prep-qa", scene_i=k, scene_n=len(ids), message=f"QA {sid}")
                log(f"  [QA {k}/{len(ids)}] {sid} | tiles={len(info['tiles'])} | valid={int(valid.sum())}")
            except Exception as e:  # noqa: BLE001
                log(f"  [WARN] QA {sid} 失败：{type(e).__name__}: {e}")
        log(f"  [{year}] 场景准备完成：{len(scenes)} 个进入镶嵌")

        for bi, (stac_band, short) in enumerate(BANDS, 1):
            status(phase="mosaic", band=f"{bi}/6 {short}", scene_i=0, scene_n=len(scenes))
            sum_arr = np.zeros(TARGET_SHAPE, dtype=np.int32)
            cnt_arr = np.zeros(TARGET_SHAPE, dtype=np.uint16)
            for si, sc in enumerate(scenes, 1):
                try:
                    bw = fetch_window(sc["item"], stac_band, sc["info"])
                    accumulate(bw, sc["valid"], sc["info"], sum_arr, cnt_arr, inside)
                    del bw
                except Exception as e:  # noqa: BLE001
                    log(f"  [WARN] {sc['sid']} {short}: {type(e).__name__}: {e}")
                status(phase="mosaic", band=f"{bi}/6 {short}", scene_i=si, scene_n=len(scenes))
                if si % 3 == 0 or si == len(scenes):
                    log(f"  [{year}] {short} {si}/{len(scenes)} | 已下载 {round(_BYTES['n']/1048576,1)} MB")
            out = np.full(TARGET_SHAPE, NODATA, dtype=np.int16)
            mask = (cnt_arr > 0) & inside
            if mask.any():
                vals = sum_arr[mask].astype(np.float32) / cnt_arr[mask]
                refl = vals * SR_SCALE + SR_OFFSET
                out[mask] = np.rint(refl * 10000).astype(np.int16)
            write_part(PARTS / f"{year}_B{bi}_{short}.tif", out, "int16", NODATA)
            if bi == 1:
                cnt8 = np.clip(cnt_arr, 0, 255).astype(np.uint8)
                cnt8[~inside] = 0
                write_part(PARTS / f"{year}_valid_count.tif", cnt8, "uint8", 0)
            del sum_arr, cnt_arr, out, mask
            log(f"  [{year}] 完成波段 {short}")

        # 合并 6 波段
        prof = dict(driver="GTiff", height=TARGET_SHAPE[0], width=TARGET_SHAPE[1], count=6,
                    dtype="int16", crs=TARGET_CRS, transform=TARGET_TRANSFORM, nodata=NODATA,
                    compress="deflate", tiled=True, blockxsize=256, blockysize=256, bigtiff="IF_SAFER")
        with rasterio.open(final, "w", **prof) as dst:
            for bi, (_, short) in enumerate(BANDS, 1):
                p = PARTS / f"{year}_B{bi}_{short}.tif"
                with rasterio.open(p) as src:
                    dst.write(src.read(1), bi)
                dst.set_band_description(bi, short)
        cnt_part = PARTS / f"{year}_valid_count.tif"
        if cnt_part.exists():
            cnt_final = OUT / f"Landsat_{year}_valid_count.tif"
            with rasterio.open(cnt_part) as src:
                profile = src.profile.copy()
                profile.update(compress="deflate")
                with rasterio.open(cnt_final, "w", **{k: v for k, v in profile.items() if k in
                                                      ("driver", "height", "width", "count", "dtype", "crs", "transform", "nodata", "compress")}) as dst:
                    dst.write(src.read(1), 1)
        status(status="year-done", year=year, message=f"完成 {year}")
        log(f"==== {year} 完成：{final.name}")

    status(status="done", message="全部年份完成")
    log("==== 全部完成")


if __name__ == "__main__":
    main()
