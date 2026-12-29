# -*- coding: utf-8 -*-
import sys, json
from pathlib import Path
import rasterio
import pyogrio
import numpy as np
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
root = Path(r"D:\32455\Users\32455\Documents\HomeWork\27毕业设计\data\清洗后的数据")
out = {}
def tif_stats(p):
    with rasterio.open(p) as ds:
        a = ds.read(1, masked=True)
        return {"file": p.name, "w": ds.width, "h": ds.height, "bands": ds.count, "dtype": str(ds.dtypes[0]), "crs": str(ds.crs), "valid": int(a.count()), "total": ds.width * ds.height}
for group, globs in {
    "Landsat": ["Landsat/Landsat_*_重庆_30m.tif"],
    "CLCD": ["CLCD/CLCD_*_重庆_30m.tif"],
    "GlobeLand30": ["地表覆盖/GlobeLand30_*_重庆_30m.tif"],
    "DEM": ["DEM/*.tif"],
    "Population": ["人口密度/人口密度_*_重庆_100m.tif"],
    "GDP": ["GDP/GDP_*_重庆_1km.tif"],
    "GDP_2025_SSP2": ["GDP/GDP_2025_SSP2_China_1km_2020price.tif"],
}.items():
    files = []
    for g in globs:
        files += sorted(root.glob(g))
    stats = []
    for p in files:
        try:
            s = tif_stats(p); stats.append(s); print(group, s["file"], s["w"], s["h"], s["bands"], "valid", s["valid"], flush=True)
        except Exception as e:
            print(group, p.name, "ERR", type(e).__name__, str(e)[:100], flush=True)
    out[group] = stats
# vectors
vec = {}
for group, globs in {
    "OSM": ["OSM/*.gpkg"],
    "GDB": ["基础地理信息/*.gpkg"],
    "Boundary": ["行政边界/重庆市_38区县.gpkg", "行政边界/重庆市行政边界.gpkg"],
}.items():
    items = []
    for g in globs:
        for p in sorted(root.glob(g)):
            try:
                layers = pyogrio.list_layers(p)
                n = 0; lcs = []
                for lay in layers:
                    info = pyogrio.read_info(p, layer=str(lay[0])); n += int(info.get("features") or 0); lcs.append([str(lay[0]), int(info.get("features") or 0)])
                items.append({"file": p.name, "features": n, "layers": len(layers), "detail": lcs})
                print(group, p.name, "features", n, "layers", len(layers), flush=True)
            except Exception as e:
                print(group, p.name, "ERR", type(e).__name__, str(e)[:100], flush=True)
    out[group] = items
Path(r"D:\32455\Users\32455\Documents\HomeWork\27毕业设计\data\清洗脚本\数据量统计.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE 数据量统计.json")
