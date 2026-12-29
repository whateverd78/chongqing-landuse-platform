# -*- coding: utf-8 -*-
"""Landsat 年度镶嵌补全覆盖：仅对当前空像元追加额外低云场景（多时相合成）。

背景：首轮每年每个 WRS 行列只取 1 个★首选场景，云/雪掩膜后仍存在空洞。
做法：
  - 读取现有 Landsat_{year}_valid_count.tif，空像元 = 待补。
  - 从 Landsat候选场景.csv 取该年其它候选（排除首轮已成功进入镶嵌的场景），
    按机型优先级 + 云量排序，逐景读取重庆范围 COG 分块（QA + 6 波段）。
  - 只把新场景的有效值累加到当前空像元；已有像元保持原值。
  - 全部补齐（或候选耗尽）后，将均值写回年度 6 波段影像和 valid_count。
输出与原文件同名（原地更新）；不覆盖已有有效像元。
进度：清洗后的数据/Landsat/Landsat进度.json 与 Landsat进度.log
"""
from __future__ import annotations

import argparse
import csv
import math
import re
import sys
import time
from collections import defaultdict

import numpy as np
import rasterio
import geopandas as gpd
from rasterio.features import geometry_mask
from rasterio.windows import Window, from_bounds
from rasterio.windows import transform as window_transform
from rasterio.warp import reproject, Resampling, transform_bounds

import landsat_cog_mosaic as base

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

BOUNDARY = base.BOUNDARY
TARGET_SHAPE = base.TARGET_SHAPE
TARGET_CRS = base.TARGET_CRS
TARGET_TRANSFORM = base.TARGET_TRANSFORM
SR_SCALE, SR_OFFSET = base.SR_SCALE, base.SR_OFFSET
NODATA = base.NODATA
BANDS = base.BANDS
QA_MASK = 0b111111
PREFERENCES = {
    2000: ["landsat-5", "landsat-7"],
    2005: ["landsat-5", "landsat-7"],
    2010: ["landsat-5", "landsat-7"],
    2015: ["landsat-8", "landsat-7"],
    2020: ["landsat-8", "landsat-7"],
    2025: ["landsat-9", "landsat-8"],
}


def parse_used() -> set:
    log = base.STATUS_LOG.read_text(encoding="utf-8", errors="ignore")
    return set(re.findall(r"\[QA \d+/\d+\] (\S+)", log))


def dst_window(info, h, w):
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
        return None
    dst_transform = window_transform(Window(c0, r0, c1 - c0, r1 - r0), TARGET_TRANSFORM)
    return r0, r1, c0, c1, dst_transform


def warp_arr(arr, info, r0, r1, c0, c1, dst_transform, dtype):
    dst = np.zeros((r1 - r0, c1 - c0), dtype=dtype)
    reproject(source=arr.astype(dtype), destination=dst,
              src_transform=info["win_transform"], src_crs=f"EPSG:{info['epsg']}",
              dst_transform=dst_transform, dst_crs=TARGET_CRS,
              src_nodata=0, dst_nodata=0, resampling=Resampling.nearest)
    return dst


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", default="2005,2015,2020,2025,2000,2010")
    ap.add_argument("--target", type=float, default=0.999, help="目标覆盖率（如 0.999）")
    args = ap.parse_args()
    years = [int(x) for x in args.years.split(",") if x.strip()]
    target_cov = args.target

    base.OUT.mkdir(parents=True, exist_ok=True)
    geom = gpd.read_file(BOUNDARY).geometry.union_all()
    inside = geometry_mask([geom], out_shape=TARGET_SHAPE, transform=TARGET_TRANSFORM, invert=True)
    n_inside = int(inside.sum())
    used = parse_used()
    rows_csv = list(csv.DictReader(open(base.CANDIDATES, encoding="utf-8-sig")))
    by_year = defaultdict(list)
    for r in rows_csv:
        by_year[int(r["year"])].append(r)

    # 重置统计起点，沿用同一进度文件
    base.S0 = time.time()
    base._BYTES["n"] = 0
    base.log(f"[补全] 起始；used 场景 {len(used)} 个；目标覆盖率 {target_cov:.2%}；年份 {years}")

    for year in years:
        final = base.OUT / f"Landsat_{year}_重庆_30m.tif"
        cnt_path = base.OUT / f"Landsat_{year}_valid_count.tif"
        if not final.exists() or not cnt_path.exists():
            base.log(f"[补全] {year} 文件不存在，跳过")
            continue
        with rasterio.open(cnt_path) as s:
            count = s.read(1)
        gaps0 = (count == 0) & inside
        G = int(gaps0.sum())
        cov0 = 1.0 - G / n_inside
        base.log(f"==== [补全] {year} 起始覆盖 {cov0:.2%}，待补像元 {G}，候选 {len(by_year.get(year, []))}")
        base.status(status="running", year=year, phase="gapfill", scene_i=0,
                    scene_n=len(by_year.get(year, [])), band="", message=f"{year} 起始覆盖 {cov0:.2%}")
        if G == 0 or cov0 >= target_cov:
            base.log(f"[补全] {year} 已达目标，跳过")
            continue

        gap_target = int(n_inside * (1 - target_cov))
        rr, cc = np.nonzero(gaps0)
        rr = rr.astype(np.int32)
        cc = cc.astype(np.int32)
        gap_ids = np.full(TARGET_SHAPE, -1, dtype=np.int32)
        gap_ids[gaps0] = np.arange(G, dtype=np.int32)
        gaps = gaps0.copy()
        gap_sum = np.zeros((len(BANDS), G), dtype=np.int32)
        gap_count = np.zeros(G, dtype=np.uint16)
        remaining = G
        base.log(f"[补全] {year} 准备候选（排除首轮已用场景）")

        cands = [r for r in by_year.get(year, []) if r["scene_id"] not in used]
        pref = PREFERENCES.get(year, [])
        def sort_key(r):
            p = r.get("platform", "")
            pri = pref.index(p) if p in pref else 99
            return (pri, float(r.get("cloud") or 99))
        cands.sort(key=sort_key)
        items = base.get_year_items(year, [r["scene_id"] for r in cands])
        base.log(f"[补全] {year} 候选 {len(cands)} 个（已排除 used）")

        n_added = 0
        for ci, r in enumerate(cands, 1):
            if remaining <= gap_target:
                base.log(f"[补全] {year} 已达目标覆盖率，停止（剩余 {remaining} 像元）")
                break
            sid = r["scene_id"]
            it = items.get(sid)
            if not it:
                continue
            info = base.prepare_info(it, geom)
            if info is None:
                continue
            try:
                qa = base.fetch_window(it, base.QA_BAND, info)
                valid = (qa & QA_MASK) == 0
                dw = dst_window(info, info["win_shape"][0], info["win_shape"][1])
                if dw is None:
                    continue
                r0, r1, c0, c1, dtf = dw
                vb = warp_arr(valid.astype(np.uint8), info, r0, r1, c0, c1, dtf, np.uint8).astype(bool)
                gw = gaps[r0:r1, c0:c1]
                gidw = gap_ids[r0:r1, c0:c1]
                m = vb & gw & (gidw >= 0)
                if not m.any():
                    continue
                gi = gidw[m]
                local = np.zeros((len(BANDS), gi.size), dtype=np.int32)
                ok = True
                for bi, (stac_band, short) in enumerate(BANDS):
                    try:
                        bw = base.fetch_window(it, stac_band, info)
                        bd = warp_arr(bw, info, r0, r1, c0, c1, dtf, np.uint16)
                        local[bi] = bd[m].astype(np.int32)
                        del bw, bd
                    except Exception as e:  # noqa: BLE001
                        base.log(f"[补全] {year} {sid} {short} 失败：{type(e).__name__}: {e}；放弃该景")
                        ok = False
                        break
                if not ok:
                    continue
                for bi in range(len(BANDS)):
                    gap_sum[bi, gi] += local[bi]
                gap_count[gi] += 1
                gw[m] = False
                filled = int(m.sum())
                remaining -= filled
                n_added += 1
                base.status(status="running", year=year, phase="gapfill", scene_i=ci,
                            scene_n=len(cands), band="", message=f"{sid} 补 {filled} 像元; 剩余 {remaining}")
                base.log(f"[补全] {year} {ci}/{len(cands)} {sid} | 新覆盖 {filled} 像元 | 剩余 {remaining} | 覆盖 {1-remaining/n_inside:.2%}")
            except Exception as e:  # noqa: BLE001
                base.log(f"[补全] {year} {sid} 失败：{type(e).__name__}: {e}")
                continue

        fill_mask = gap_count > 0
        nfill = int(fill_mask.sum())
        base.log(f"[补全] {year} 候选处理完：新增场景 {n_added} 个，填补像元 {nfill}，剩余空洞 {remaining}")
        if nfill > 0:
            fr = rr[fill_mask]
            fc = cc[fill_mask]
            gc = gap_count[fill_mask].astype(np.float32)
            for bi, (stac_band, short) in enumerate(BANDS):
                vals = gap_sum[bi, fill_mask].astype(np.float32) / gc
                refl = vals * SR_SCALE + SR_OFFSET
                scaled = np.rint(refl * 10000).astype(np.int16)
                with rasterio.open(final, "r+") as ds:
                    arr = ds.read(bi + 1)
                    arr[fr, fc] = scaled
                    ds.write(arr, bi + 1)
                del arr, vals, refl, scaled
                base.log(f"[补全] {year} 写回波段 {short}")
            new_count = count.copy()
            new_count[fr, fc] = np.clip(gap_count[fill_mask], 0, 255).astype(np.uint8)
            with rasterio.open(cnt_path, "r+") as ds:
                ds.write(new_count, 1)
            count = new_count
            del new_count
        new_cov = 1.0 - remaining / n_inside
        base.log(f"==== [补全] {year} 完成：覆盖 {new_cov:.2%}，剩余空洞 {remaining}")
        base.status(status="running", year=year, phase="gapfill-done", message=f"{year} 覆盖 {new_cov:.2%}")

    base.status(status="done", phase="gapfill-done", message="补全覆盖完成")
    base.log("[补全] 全部完成")


if __name__ == "__main__":
    main()
