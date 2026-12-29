# -*- coding: utf-8 -*-
"""修复 T2a 中 Landsat 2025 缺测的样本点。

现象：S0038 等 23 条样本中心位于 Landsat 2025 无数据像元（原始 -2000/-9999），
图斑出现一半灰色，这不是加载问题，而是 2025 Landsat 的缺测。
处理：删除 2025 中心缺测的参考样本，用同类别、同 split 的 CLCD 2025 有效点替换；
保留其余样本 ID 不变，新增 ID 为 S1801...；随后重生成核验页。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio
from rasterio.windows import Window
from shapely.geometry import Point
from scipy.ndimage import binary_erosion

MAIN = Path(__file__).resolve().parents[2]
SAMPLES_GEO = MAIN / "../data/处理后的数据/samples/samples_reference.geojson"
MANIFEST = MAIN / "../data/处理后的数据/samples/review_manifest.json"
CLCD = MAIN.parent / "数据集/清洗后的数据/CLCD/CLCD_2025_重庆_30m.tif"
LANDSAT = MAIN.parent / "数据集/清洗后的数据/Landsat/Landsat_2025_重庆_30m.tif"
STATIC = MAIN / "backend/app/static/samples/reference_samples.json"

sys.path.insert(0, str(MAIN / "analysis"))
from common import landcover as lc  # noqa: E402


def valid_landsat_2025(src, row, col, radius=2):
    win = Window(col - radius, row - radius, radius * 2 + 1, radius * 2 + 1)
    a = src.read(1, window=win)
    return bool(np.isfinite(a).all() and (a > -1000).all())


def valid_core_at(valid_core, row, col):
    return bool(0 <= row < valid_core.shape[0] and 0 <= col < valid_core.shape[1] and valid_core[row, col])


def main():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))["samples"]
    geodf = gpd.read_file(SAMPLES_GEO)
    assert len(manifest) == len(geodf) == 1800, (len(manifest), len(geodf))
    # 用 manifest 的坐标/ID 为样本对齐（之前 manifest 就是按 samples 顺序生成的）
    with rasterio.open(LANDSAT) as land:
        invalid = []
        for s in manifest:
            row, col = land.index(s["lng"], s["lat"])
            a = land.read(1, window=Window(col, row, 1, 1))[0, 0]
            if not (np.isfinite(a) and a > -1000):
                invalid.append(s["id"])
        print("invalid 2025 center", len(invalid), invalid, flush=True)
        if not invalid:
            print("nothing to repair"); return
        valid_land = land.read(1) > -1000
        valid_core = binary_erosion(valid_land, structure=np.ones((5, 5), dtype=bool))
        transform = land.transform
        h, w = land.height, land.width

    with rasterio.open(CLCD) as csrc:
        clcd_raw = csrc.read(1)
        clcd = np.zeros(clcd_raw.shape, dtype=np.uint8)
        for k, v in lc.RECLASS_CLCD_TO_SIX.items():
            clcd[clcd_raw == k] = v
        ctransform = csrc.transform
        assert clcd.shape == valid_land.shape

    existing = {(int(round((s["lat"] - transform.f) / transform.e)),
                 int(round((s["lng"] - transform.c) / transform.a))) for s in manifest}
    existing.update({(r, c) for (r, c) in existing})
    rng = np.random.default_rng(20261227)
    replacements = []
    used_classes = {}
    for s in manifest:
        if s["id"] not in invalid:
            continue
        code = int(s["class"])
        if code not in used_classes:
            used_classes[code] = np.flatnonzero((clcd == code) & valid_core)
        idx = used_classes[code]
        found = None
        for _ in range(500):
            pick = int(idx[rng.integers(0, len(idx))])
            rr, cc = divmod(pick, w)
            # 与现有点保持至少 5 像元的距离，避免重叠
            if any(abs(rr - r) <= 5 and abs(cc - c) <= 5 for r, c in existing):
                continue
            if not valid_core_at(valid_core, rr, cc):
                continue
            found = (rr, cc)
            break
        if found is None:
            raise SystemExit(f"无法为 {s['id']}（class {code}）找到有效替换点")
        rr, cc = found
        lng, lat = rasterio.transform.xy(transform, rr, cc, offset="center")
        existing.add((rr, cc))
        replacements.append({
            "id": f"S{1801 + len(replacements):04d}",
            "epoch": 2025, "class": code, "split": s["split"],
            "lng": round(float(lng), 6), "lat": round(float(lat), 6),
            "source": "CLCD 2025 分层随机参考样本（非人工标注；2026-12-27 替换 2025 Landsat 缺测点）",
        })
    kept = [s for s in manifest if s["id"] not in invalid]
    all_rows = kept + replacements
    assert len(all_rows) == 1800
    gdf = gpd.GeoDataFrame(all_rows, geometry=[Point(r["lng"], r["lat"]) for r in all_rows], crs="EPSG:4490")
    gdf = gdf[["id", "epoch", "class", "split", "lng", "lat", "source", "geometry"]]
    gdf.to_file(SAMPLES_GEO, driver="GeoJSON")
    gdf[gdf["split"] == "train"].to_file(SAMPLES_GEO.parent / "train_reference.geojson", driver="GeoJSON")
    gdf[gdf["split"] == "val"].to_file(SAMPLES_GEO.parent / "val_reference.geojson", driver="GeoJSON")
    static_rows = [{
        "id": r["id"], "epoch": int(r["epoch"]), "class": int(r["class"]),
        "name": lc.CLASS_NAMES_ZH[int(r["class"])], "split": r["split"],
        "lng": float(r["lng"]), "lat": float(r["lat"]), "source": r["source"],
    } for r in all_rows]
    STATIC.write_text(json.dumps(static_rows, ensure_ascii=False), encoding="utf-8")
    print("replaced", len(invalid), "new IDs", [r["id"] for r in replacements])
    print("class counts", {c: sum(1 for r in all_rows if r["class"] == c) for c in [10,20,30,40,50,60]})
    print("train/val", sum(1 for r in all_rows if r["split"] == "train"), sum(1 for r in all_rows if r["split"] == "val"))


if __name__ == "__main__":
    main()
