# -*- coding: utf-8 -*-
"""用 CLCD 2025 真实参考分类生成本项目参考样本库（每类 300，7:3）。

注意：这些是 CLCD 参考标签的分层随机样本，不是人工标注训练样本；
用于参考验证/样本库占位，来源字段会明确标注。
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

_MAIN = Path(__file__).resolve().parents[2]
_DATA = _MAIN.parent / "data" / "清洗后的数据"
for _p in (_MAIN, _MAIN.parent):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np
import geopandas as gpd
import rasterio
from shapely.geometry import Point
from sklearn.model_selection import train_test_split

from analysis.common import landcover as lc

CLCD = _DATA / "CLCD" / "CLCD_2025_重庆_30m.tif"
OUT = _MAIN.parent / "data" / "处理后的数据" / "samples"
STATIC = _MAIN / "backend" / "app" / "static" / "samples"
CLASS_COLORS = {10: "#FDE9A9", 20: "#1A9850", 30: "#A6D96A", 40: "#2166AC", 50: "#D73027", 60: "#BDBDBD"}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    STATIC.mkdir(parents=True, exist_ok=True)
    with rasterio.open(CLCD) as src:
        h = max(1, round(src.height / 8))  # 8 秒采样，保留原始像元类别
        w = max(1, round(src.width / 8))
        arr = src.read(1, out_shape=(h, w), resampling=rasterio.enums.Resampling.nearest)
        transform = src.transform * src.transform.scale(src.width / w, src.height / h)
        crs = src.crs
    cls = np.zeros(arr.shape, dtype=np.uint8)
    for k, v in lc.RECLASS_CLCD_TO_SIX.items():
        cls[arr == k] = v
    rng = np.random.default_rng(42)
    rows = []
    full_arr = None
    for code in sorted(lc.CLASS_NAMES_ZH):
        idx = np.flatnonzero((cls == code).ravel())
        rr = cc = None
        if idx.size >= 300:
            pick = rng.choice(idx, size=300, replace=False)
            rr, cc = pick // w, pick % w
            xs, ys = rasterio.transform.xy(transform, rr, cc, offset="center")
        else:
            # 稀有类别在 1/8 抽样下不足 300，回退到全分辨率读取（仅该类别）
            if full_arr is None:
                with rasterio.open(CLCD) as src:
                    full_arr = src.read(1)
                    full_tr = src.transform
                    full_h, full_w = src.height, src.width
            full_cls = np.zeros(full_arr.shape, dtype=np.uint8)
            for k, v in lc.RECLASS_CLCD_TO_SIX.items():
                full_cls[full_arr == k] = v
            fidx = np.flatnonzero((full_cls == code).ravel())
            if fidx.size < 300:
                print("class short even full", code, fidx.size)
                continue
            pick = rng.choice(fidx, size=300, replace=False)
            rr, cc = pick // full_w, pick % full_w
            xs, ys = rasterio.transform.xy(full_tr, rr, cc, offset="center")
        for x, y in zip(xs, ys):
            rows.append({"epoch": 2025, "class": int(code), "lng": round(float(x), 6), "lat": round(float(y), 6), "source": "CLCD 2025 分层随机参考样本（非人工标注）"})
    gdf = gpd.GeoDataFrame(rows, geometry=[Point(r["lng"], r["lat"]) for r in rows], crs=crs)
    train, val = train_test_split(gdf, test_size=0.3, stratify=gdf["class"], random_state=42)
    train["split"] = "train"; val["split"] = "val"
    gdf = gpd.GeoDataFrame(pd_concat([train, val]), geometry="geometry", crs=crs)
    gdf.to_file(OUT / "samples_reference.geojson", driver="GeoJSON")
    train.to_file(OUT / "train_reference.geojson", driver="GeoJSON")
    val.to_file(OUT / "val_reference.geojson", driver="GeoJSON")
    # 静态 JSON 供后台数据管理本地回退
    static_rows = []
    for _, r in gdf.iterrows():
        static_rows.append({"epoch": int(r["epoch"]), "class": int(r["class"]), "name": lc.CLASS_NAMES_ZH[int(r["class"])], "split": r["split"], "lng": float(r["lng"]), "lat": float(r["lat"]), "source": r["source"]})
    (STATIC / "reference_samples.json").write_text(json.dumps(static_rows, ensure_ascii=False), encoding="utf-8")
    print("samples", len(gdf), "train", len(train), "val", len(val))


def pd_concat(frames):
    import pandas as pd
    return pd.concat(frames, ignore_index=True)


if __name__ == "__main__":
    main()
