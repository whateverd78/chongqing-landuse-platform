# -*- coding: utf-8 -*-
"""探查原始数据：DEM / GlobeLand30 / 行政边界 / 基础地理信息 GDB。"""
import glob, os, sys, zipfile, tempfile, hashlib
import numpy as np
import rasterio
import geopandas as gpd
import pyogrio

RAW = r"D:\32455\Users\32455\Documents\HomeWork\27毕业设计\data\原始数据"


def vsizip(zp, member):
    p = zp.replace("\\", "/")
    return f"/vsizip/{p}/{member}"


print("===== DEM (GDEMV3) =====")
dem_zips = sorted(glob.glob(os.path.join(RAW, "DEM_GDEMV3_30m", "*.zip")))
print("zip count:", len(dem_zips), "| first:", os.path.basename(dem_zips[0]))
zf = zipfile.ZipFile(dem_zips[0])
print("members:", zf.namelist())
dem_member = [n for n in zf.namelist() if n.endswith("_dem.tif")][0]
with rasterio.open(vsizip(dem_zips[0], dem_member)) as src:
    print("crs:", src.crs, "| bounds:", tuple(round(v, 4) for v in src.bounds))
    print("res:", src.res, "| shape:", src.shape, "| dtype:", src.dtypes, "| nodata:", src.nodata)
    a = src.read(1)
    print("min/max/mean:", float(np.nanmin(a)), float(np.nanmax(a)), round(float(np.nanmean(a)), 2))

print("\n===== GlobeLand30 =====")
for year in ["2000年", "2010年", "2020年"]:
    d = os.path.join(RAW, "重庆地表覆盖", year)
    zs = sorted(glob.glob(os.path.join(d, "*.zip")))
    print(f"-- {year}: {len(zs)} zips: {[os.path.basename(z) for z in zs]}")
    if not zs:
        continue
    zf = zipfile.ZipFile(zs[0])
    tif = [n for n in zf.namelist() if n.lower().endswith(".tif")]
    print("   tif:", tif)
    if tif:
        with rasterio.open(vsizip(zs[0], tif[0])) as src:
            print("   crs:", src.crs, "| bounds:", tuple(round(v, 3) for v in src.bounds))
            print("   res:", src.res, "| shape:", src.shape, "| dtype:", src.dtypes, "| nodata:", src.nodata)
            a = src.read(1)
            vals, cnts = np.unique(a, return_counts=True)
            print("   unique:", dict(zip(vals.tolist()[:15], cnts.tolist()[:15])))

# 校验 2010 与 2020 文件夹内文件是否完全相同
print("\n-- hash 2010 vs 2020 --")
for nm in sorted(os.listdir(os.path.join(RAW, "重庆地表覆盖", "2010年"))):
    p10 = os.path.join(RAW, "重庆地表覆盖", "2010年", nm)
    p20 = os.path.join(RAW, "重庆地表覆盖", "2020年", nm)
    if not os.path.exists(p20):
        p20b = p20.replace("_2020", "_2010")
        print("  name mismatch, lookup:", os.path.basename(p20b), os.path.exists(p20b))
        p20 = p20b
    if os.path.exists(p20) and os.path.isfile(p10):
        h10 = hashlib.md5(open(p10, "rb").read()).hexdigest()
        h20 = hashlib.md5(open(p20, "rb").read()).hexdigest() if os.path.exists(p20) else "NA"
        print(f"  {nm}: same={h10==h20} | hash10={h10[:8]} hash20={h20[:8]}")

print("\n===== 行政边界 GeoJSON =====")
bg = os.path.join(RAW, "重庆市行政区划可视化.geojson")
g = gpd.read_file(bg)
print("crs:", g.crs, "| rows:", len(g), "| cols:", list(g.columns))
print("geom types:", g.geometry.type.unique(), "| valid:", g.geometry.is_valid.tolist(), "| empty:", g.geometry.is_empty.tolist())
print("bounds:", tuple(round(v, 4) for v in g.total_bounds))
print("area(deg^2):", round(float(g.geometry.area.sum()), 4))

print("\n===== 基础地理信息 GDB =====")
outer = os.path.join(RAW, "重庆地区块公共版基础地理信息数据.zip")
tmp = tempfile.mkdtemp(prefix="gdb_inspect_")
with zipfile.ZipFile(outer) as zf:
    zf.extractall(tmp)
print("extracted:", os.listdir(tmp))
for inner_zip in glob.glob(os.path.join(tmp, "*.zip")):
    with zipfile.ZipFile(inner_zip) as z2:
        z2.extractall(tmp)
for gdb in glob.glob(os.path.join(tmp, "*.gdb")):
    print("-- gdb:", os.path.basename(gdb))
    try:
        layers = pyogrio.list_layers(gdb)
        for lay, geom in layers:
            try:
                info = pyogrio.read_info(gdb, layer=lay)
                print(f"   layer={lay} geom={geom} features={info.get('features')} crs={info.get('crs')} fields={list(info.get('fields', []))[:20]}")
            except Exception as e:
                print(f"   layer={lay} ERR {type(e).__name__}: {str(e)[:120]}")
    except Exception as e:
        print("  list_layers ERR", type(e).__name__, str(e)[:200])
