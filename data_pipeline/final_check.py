# -*- coding: utf-8 -*-
"""最终质检：抽查新增清洗产物的 CRS/nodata/值域与要素 CRS。"""
import sys

import numpy as np
import pyogrio
import rasterio

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

checks = [
    ("CLCD/CLCD_2025_重庆_30m.tif", "uint8", 0),
    ("CLCD/CLCD_2000_重庆_30m.tif", "uint8", 0),
    ("GDP/GDP_2020_重庆_1km.tif", "float32", -9999),
    ("人口密度/人口密度_2020_重庆_100m.tif", "float32", -9999),
]
for rel, dtype, nd in checks:
    with rasterio.open("data/清洗后的数据/" + rel) as ds:
        a = ds.read(1)
        print(f"{rel}: crs={ds.crs} shape={ds.shape} dtype={ds.dtypes[0]} nodata={ds.nodata} "
              f"min={a[a!=ds.nodata].min()} max={a[a!=ds.nodata].max()}")

# CLCD 2025 背景0像元占比（界内）
with rasterio.open("data/清洗后的数据/CLCD/CLCD_2025_重庆_30m.tif") as ds:
    a = ds.read(1)
    n_zero = int((a == 0).sum())
    print(f"CLCD_2025 0 像元数={n_zero} 占 {n_zero / a.size * 100:.2f}%")

for f in ["OSM_重庆_道路.gpkg", "OSM_重庆_POI.gpkg", "OSM_重庆_地名.gpkg", "OSM_重庆_水系.gpkg"]:
    meta = pyogrio.read_info("data/清洗后的数据/OSM/" + f)
    print(f"{f}: crs={meta['crs']} features={meta['features']} geom={meta['geometry_type']}")
