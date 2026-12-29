# -*- coding: utf-8 -*-
"""清洗已下载的重庆数据，输出到 ../清洗后的数据。

处理对象：
  1. ASTER GDEM V3 30m（30 幅，EPSG:4326，1 弧秒）→ 拼接、重投影 EPSG:4490、按重庆市边界掩膜
  2. GlobeLand30 2000 / 2010（各 4 幅，EPSG:32648，30m）→ 拼接、重投影 EPSG:4490、边界掩膜（最近邻）
     2020 文件夹内 4 个 zip 经 MD5 校验与 2010 完全相同，判定为误放，跳过并记为缺口
  3. 基础地理信息 GDB（H48/H49/I49 三图幅）→ 同名图层合并、按重庆市边界裁剪 → 一个 GPKG
  4. 行政边界 → 复制为 GeoJSON 并另存 EPSG:4490 的 GPKG

原则：只使用真实下载数据，不编造任何文件或数值。
"""
from __future__ import annotations

import contextlib
import glob
import hashlib
import json
import math
import os
import shutil
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import pyogrio
import rasterio
from rasterio.features import geometry_mask
from rasterio.merge import merge
from rasterio.transform import Affine
from rasterio.warp import Resampling, reproject as warp_reproject
from shapely import make_valid

# ---------------------------------------------------------------------------
# 路径
# ---------------------------------------------------------------------------
SCRIPT = Path(__file__).resolve()
DATA_ROOT = SCRIPT.parents[2] / "data"            # .../data
RAW = DATA_ROOT / "原始数据"
OUT = DATA_ROOT / "清洗后的数据"
DEM_RAW = RAW / "DEM_GDEMV3_30m"
GLC_RAW = RAW / "重庆地表覆盖"
# 行政边界文件（用户可能把它移动到子目录，按候选路径探测）
BOUNDARY_CANDIDATES = [
    RAW / "重庆市行政区划可视化" / "重庆市行政边界.geojson",   # 兼容旧命名
    RAW / "重庆市行政区划可视化" / "重庆市行政区划可视化.geojson",
    RAW / "重庆市行政区划可视化" / "重庆市_市.geojson",
    RAW / "重庆市行政区划可视化.geojson",
]
BOUNDARY_FILE = next((p for p in BOUNDARY_CANDIDATES if p.exists()), BOUNDARY_CANDIDATES[1])
GDB_ZIP = RAW / "重庆地区块公共版基础地理信息数据.zip"

OUT_DEM = OUT / "DEM"
OUT_GLC = OUT / "地表覆盖"
OUT_GDB = OUT / "基础地理信息"
OUT_BND = OUT / "行政边界"

RES = 1.0 / 3600.0          # 1 弧秒（约 30m）
NODATA_DEM = -9999
GLC_NODATA = 0

LOG: list[str] = []

# 控制台（PowerShell / cmd）默认可能是 GBK，强制 UTF-8 输出避免中文/符号编码报错
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def log(msg: str = "") -> None:
    print(msg, flush=True)
    LOG.append(str(msg))


def md5_file(p: str | Path) -> str:
    h = hashlib.md5()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def vsizip(zp: str | Path, member: str) -> str:
    return "/vsizip/" + str(zp).replace("\\", "/") + "/" + member


def tif_members(zp: str | Path) -> list[str]:
    with zipfile.ZipFile(zp) as zf:
        return [n for n in zf.namelist() if n.lower().endswith(".tif") and not n.endswith("/")]


def _geom_family(gt: str) -> str:
    """把几何类型归到点/线/面三族，用于过滤裁剪产生的退化几何。"""
    if gt in ("Point", "MultiPoint"):
        return "point"
    if gt in ("LineString", "MultiLineString", "LinearRing"):
        return "line"
    if gt in ("Polygon", "MultiPolygon"):
        return "polygon"
    return "other"


# GlobeLand30 地类代码（原样保留，供参考/精度验证）
GLC_LEGEND = {
    "10": "耕地", "20": "林地", "30": "草地", "40": "灌木地",
    "50": "湿地", "60": "水体", "70": "苔原", "80": "人造地表",
    "90": "裸地", "100": "冰川和永久积雪", "0": "NoData",
}


# ---------------------------------------------------------------------------
# 行政边界
# ---------------------------------------------------------------------------
def load_boundary():
    g = gpd.read_file(BOUNDARY_FILE)
    if g.crs is None:
        g = g.set_crs("EPSG:4490")
    else:
        g = g.to_crs("EPSG:4490")
    g["geometry"] = g.geometry.make_valid()
    geom = make_valid(g.geometry.union_all())
    # 结合率参考：投影到 CGCS2000 高斯-克吕格带 36 求面积
    area_km2 = float(gpd.GeoSeries([geom], crs="EPSG:4490").to_crs("EPSG:4527").area.iloc[0] / 1e6)
    return g, geom, area_km2


def target_grid(geom):
    """输出目标网格：EPSG:4490，1 弧秒，覆盖边界 bbox。"""
    minx, miny, maxx, maxy = geom.bounds
    left = math.floor(minx * 3600) / 3600
    top = math.ceil(maxy * 3600) / 3600
    width = int(math.ceil((maxx - left) * 3600))
    height = int(math.ceil((top - miny) * 3600))
    transform = Affine.translation(left, top) * Affine.scale(RES, -RES)
    return transform, width, height


# ---------------------------------------------------------------------------
# DEM
# ---------------------------------------------------------------------------
def process_dem(geom, dst_transform, width, height):
    zips = sorted(glob.glob(str(DEM_RAW / "*.zip")))
    log(f"[DEM] 输入 {len(zips)} 幅 zip")
    if not zips:
        raise SystemExit("数据缺口：未找到 DEM zip")

    minx, miny, maxx, maxy = geom.bounds
    pad = 0.01
    bounds_4326 = (minx - pad, miny - pad, maxx + pad, maxy + pad)

    with contextlib.ExitStack() as stack:
        srcs = []
        for zp in zips:
            members = [m for m in tif_members(zp) if m.lower().endswith("_dem.tif")]
            if not members:
                log(f"  [WARN] {os.path.basename(zp)} 无 _dem.tif，跳过")
                continue
            ds = stack.enter_context(rasterio.open(vsizip(zp, members[0])))
            srcs.append(ds)
        log(f"  [DEM] 打开 {len(srcs)} 个栅格，开始拼接...")
        mosaic, mtrans = merge(
            srcs, bounds=bounds_4326, res=(RES, RES),
            nodata=NODATA_DEM, dtype="int16", resampling=Resampling.bilinear,
        )
    log(f"  [DEM] 拼接结果 shape={mosaic.shape}")

    dst = np.full((height, width), NODATA_DEM, dtype=np.int16)
    warp_reproject(
        source=mosaic, destination=dst,
        src_transform=mtrans, src_crs="EPSG:4326",
        dst_transform=dst_transform, dst_crs="EPSG:4490",
        src_nodata=NODATA_DEM, dst_nodata=NODATA_DEM,
        resampling=Resampling.bilinear,
    )
    del mosaic
    inside = geometry_mask([geom], out_shape=(height, width), transform=dst_transform, invert=True)
    dst[~inside] = NODATA_DEM
    log("  [DEM] 重投影 + 边界掩膜完成")

    out_path = OUT_DEM / "重庆市_DEM_30m.tif"
    profile = dict(
        driver="GTiff", height=height, width=width, count=1, dtype="int16",
        crs="EPSG:4490", transform=dst_transform, nodata=NODATA_DEM,
        compress="lzw", tiled=True, blockxsize=256, blockysize=256,
        bigtiff="IF_SAFER",
    )
    with rasterio.open(out_path, "w", **profile) as d:
        d.write(dst, 1)

    valid = dst[dst != NODATA_DEM]
    stats = {
        "min": int(valid.min()), "max": int(valid.max()),
        "mean": round(float(valid.mean()), 2),
        "valid_pixels": int(valid.size),
    }
    log(f"  [DEM] 输出 {out_path.name} | {width}x{height} | min={stats['min']} max={stats['max']} mean={stats['mean']}")
    meta = {
        "file": "DEM/重庆市_DEM_30m.tif", "type": "raster",
        "crs": "EPSG:4490", "resolution_deg": round(RES, 10),
        "shape": [height, width],
        "bounds": [round(v, 6) for v in (dst_transform.c, dst_transform.f + dst_transform.e * height,
                                          dst_transform.c + dst_transform.a * width, dst_transform.f)],
        "nodata": NODATA_DEM, "stats": stats,
        "source": "ASTER GDEM V3 30m（EPSG:4326，30 幅，105-111E/28-33N）",
        "processing": "拼接 → 双线性重投影到 EPSG:4490（1弧秒）→ 按重庆市边界掩膜",
    }
    return meta


# ---------------------------------------------------------------------------
# GlobeLand30
# ---------------------------------------------------------------------------
def process_glc_year(year: str, geom, dst_transform, width, height):
    folder = GLC_RAW / f"{year}年"
    zips = sorted(glob.glob(str(folder / "*.zip")))
    log(f"[GLC {year}] 输入 {len(zips)} 幅 zip")
    if not zips:
        return None, None

    # 注意：4 幅分属两个 UTM 带（N48_* 为 EPSG:32648，N49_* 为 EPSG:32649），
    # 不能直接 merge；改为逐幅重投影到同一目标网格（EPSG:4490, 1 弧秒）再叠加。
    dst = np.zeros((height, width), dtype=np.uint8)
    done = 0
    for zp in zips:
        ms = tif_members(zp)
        if not ms:
            log(f"  [WARN] {os.path.basename(zp)} 无 tif，跳过")
            continue
        with rasterio.open(vsizip(zp, ms[0])) as src:
            log(f"  [GLC {year}] 重投影 {os.path.basename(zp)} | src_crs={src.crs} | shape={src.shape}")
            src_arr = src.read(1)
            warp_reproject(
                source=src_arr, destination=dst,
                src_transform=src.transform, src_crs=src.crs,
                dst_transform=dst_transform, dst_crs="EPSG:4490",
                src_nodata=GLC_NODATA, dst_nodata=GLC_NODATA,
                resampling=Resampling.nearest,
                init_dest_nodata=False,
            )
            del src_arr
        done += 1
    log(f"  [GLC {year}] 完成 {done} 幅重投影并合并到目标网格")
    inside = geometry_mask([geom], out_shape=(height, width), transform=dst_transform, invert=True)
    dst[~inside] = GLC_NODATA

    out_path = OUT_GLC / f"GlobeLand30_{year}_重庆_30m.tif"
    profile = dict(
        driver="GTiff", height=height, width=width, count=1, dtype="uint8",
        crs="EPSG:4490", transform=dst_transform, nodata=GLC_NODATA,
        compress="lzw", tiled=True, blockxsize=256, blockysize=256,
        bigtiff="IF_SAFER",
    )
    with rasterio.open(out_path, "w", **profile) as d:
        d.write(dst, 1)

    vals, cnts = np.unique(dst[inside], return_counts=True)
    cls_counts = {str(int(v)): int(c) for v, c in zip(vals, cnts) if v != GLC_NODATA}
    log(f"  [GLC {year}] 输出 {out_path.name} | 地类值计数={cls_counts}")
    meta = {
        "file": f"地表覆盖/GlobeLand30_{year}_重庆_30m.tif", "type": "raster",
        "crs": "EPSG:4490", "resolution_deg": round(RES, 10),
        "shape": [height, width], "nodata": GLC_NODATA,
        "class_pixel_counts": cls_counts,
        "source": f"GlobeLand30 {year}（EPSG:32648，4 幅，30m）",
        "processing": "拼接 → 最近邻重投影到 EPSG:4490（1弧秒）→ 按重庆市边界掩膜",
    }
    return meta, out_path


# ---------------------------------------------------------------------------
# GDB 基础地理信息
# ---------------------------------------------------------------------------
def process_gdb(geom):
    tmpd = tempfile.mkdtemp(prefix="cq_gdb_")
    try:
        with zipfile.ZipFile(GDB_ZIP) as zf:
            zf.extractall(tmpd)
        for inner in glob.glob(os.path.join(tmpd, "*.zip")):
            with zipfile.ZipFile(inner) as z2:
                z2.extractall(tmpd)
        gdbs = sorted(glob.glob(os.path.join(tmpd, "*.gdb")))
        log(f"[GDB] 解压到临时目录，发现 {len(gdbs)} 个 GDB: {[os.path.basename(g) for g in gdbs]}")

        boundary_gdf = gpd.GeoDataFrame({"name": ["重庆市"]}, geometry=[geom], crs="EPSG:4490")
        layer_geoms = {row[0]: row[1] for row in pyogrio.list_layers(gdbs[0])}
        layers = list(layer_geoms)
        out_gpkg = OUT_GDB / "重庆市基础地理信息_裁剪.gpkg"
        if out_gpkg.exists():
            out_gpkg.unlink()

        layer_meta = []
        for lay in layers:
            frames = []
            for gdb in gdbs:
                try:
                    df = gpd.read_file(gdb, layer=lay, engine="pyogrio")
                except Exception as e:  # noqa: BLE001
                    log(f"  [GDB] 读取 {os.path.basename(gdb)}/{lay} 失败: {type(e).__name__}")
                    continue
                if df is None or df.empty:
                    continue
                frames.append(df)
            if not frames:
                log(f"  [GDB] {lay}: 全部图幅为空，跳过")
                continue
            g = gpd.GeoDataFrame(pd.concat(frames, ignore_index=True))
            if g.crs is None:
                g = g.set_crs("EPSG:4490", allow_override=True)
            else:
                g = g.to_crs("EPSG:4490")
            g["geometry"] = g.geometry.make_valid()
            # 裁剪后原始的 SHAPE_Length/SHAPE_Area 已失效，删除避免误用
            g = g.drop(columns=[c for c in ("SHAPE_Length", "SHAPE_Area") if c in g.columns])
            g = gpd.clip(g, boundary_gdf)
            g = g.reset_index(drop=True)
            g = g[~g.geometry.is_empty & g.geometry.notna()]
            # 按原始图层几何维度过滤裁剪产生的退化几何（如水面图层里混入的线/点）
            fam = _geom_family(layer_geoms.get(lay, ""))
            if fam != "other":
                before = len(g)
                g = g[g.geometry.geom_type.map(_geom_family) == fam].reset_index(drop=True)
                if before - len(g):
                    log(f"  [GDB] {lay}: 过滤退化几何 {before - len(g)} 个")
            if g.empty:
                log(f"  [GDB] {lay}: 裁剪后为空，跳过")
                continue
            g.to_file(out_gpkg, layer=lay, driver="GPKG", engine="pyogrio",
                      promote_to_multi=True)
            layer_meta.append({"layer": lay, "features": int(len(g)),
                               "geom_type": sorted(g.geometry.geom_type.unique().tolist()),
                               "fields": list(g.columns)})
            log(f"  [GDB] {lay}: 裁剪后 {len(g)} 个要素 | 字段 {list(g.columns)[:8]}")

        meta = {
            "file": "基础地理信息/重庆市基础地理信息_裁剪.gpkg",
            "type": "vector",
            "crs": "EPSG:4490",
            "layers": layer_meta,
            "source": "重庆地区块公共版基础地理信息数据（H48/H49/I49 三个 GDB 图幅，CGCS2000）",
            "processing": "同名图层跨图幅合并 → 按重庆市边界裁剪 → 按原图层几何维度过滤退化几何 → 统一 Multi* 几何写入 GPKG；删除裁剪后失效的 SHAPE_Length/SHAPE_Area",
            "note": "各图幅 GDB 为方形图幅，已按重庆市行政边界裁剪为重庆范围",
        }
        return meta
    finally:
        shutil.rmtree(tmpd, ignore_errors=True)


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------
def main() -> None:
    t0 = time.time()
    log("=" * 70)
    log("清洗开始 " + time.strftime("%Y-%m-%d %H:%M:%S"))
    for d in (OUT, OUT_DEM, OUT_GLC, OUT_GDB, OUT_BND):
        d.mkdir(parents=True, exist_ok=True)

    g, geom, area_km2 = load_boundary()
    log(f"[边界] 读取 {BOUNDARY_FILE.name} | EPSG:4490 | 面积(4527投影)≈{area_km2:.1f} km2")
    log(f"[边界] 范围: {tuple(round(v, 4) for v in geom.bounds)}")

    # 行政边界输出
    shutil.copyfile(BOUNDARY_FILE, OUT_BND / "重庆市行政边界.geojson")
    bnd_out = gpd.GeoDataFrame(g.drop(columns="geometry"),
                               geometry=[geom], crs="EPSG:4490")
    bnd_out.to_file(OUT_BND / "重庆市行政边界.gpkg", layer="重庆市行政边界",
                    driver="GPKG", engine="pyogrio")
    log("[边界] 已输出 GeoJSON / GPKG")

    dst_transform, width, height = target_grid(geom)
    log(f"[网格] EPSG:4490 | 1弧秒 | {width}x{height} | 起点 ({dst_transform.c:.4f},{dst_transform.f:.4f})")

    outputs = [
        {
            "file": "行政边界/重庆市行政边界.geojson", "type": "vector", "crs": "EPSG:4490",
            "note": "从 原始数据/重庆市行政区划可视化.geojson 原样复制（单要素 MultiPolygon）",
        },
        {
            "file": "行政边界/重庆市行政边界.gpkg", "type": "vector", "crs": "EPSG:4490",
            "note": "用于裁剪的重庆市级边界（合并为单面）",
        },
    ]
    gaps = []
    notes = []

    # 1) DEM
    outputs.append(process_dem(geom, dst_transform, width, height))

    # 2) GlobeLand30（校验 2020 是否与 2010 重复）
    glc_2010 = sorted(glob.glob(str(GLC_RAW / "2010年" / "*.zip")))
    glc_2020 = sorted(glob.glob(str(GLC_RAW / "2020年" / "*.zip")))
    h10 = {os.path.basename(p): md5_file(p) for p in glc_2010}
    h20 = {os.path.basename(p): md5_file(p) for p in glc_2020}
    dup_2020 = bool(glc_2010 and glc_2020 and h10 == {k: v for k, v in h20.items() if k in h10} and len(h20) == len(h10))

    for year in ("2000", "2010"):
        meta, _ = process_glc_year(year, geom, dst_transform, width, height)
        if meta:
            outputs.append(meta)
    if dup_2020:
        log("[GLC 2020] 4 个 zip 与 2010 的 MD5 完全一致 → 判定为误放的 2010 数据，不生成 2020 成品")
        gaps.append({
            "item": "GlobeLand30 2020 年",
            "reason": "2020年文件夹内 4 个 zip 的文件名与 MD5 均与 2010 年完全相同，为误放副本；未生成 2020 数据",
            "action": "重新下载真正的 GlobeLand30 2020 年 4 幅（N48_25/N48_30/N49_25/N49_30），放入 原始数据/重庆地表覆盖/2020年/ 后重跑本脚本",
        })
    else:
        meta, _ = process_glc_year("2020", geom, dst_transform, width, height)
        if meta:
            outputs.append(meta)

    # 3) 基础地理信息 GDB
    outputs.append(process_gdb(geom))

    # 4) 缺口 / 待处理数据
    pop_dirs = [
        RAW / "geodata_长江经济带100m人口密度_2000-2020",
        RAW / "长江经济带 100m 人口密度",
    ]
    pop_raster = []
    for d in pop_dirs:
        if d.exists():
            for pat in ("*.tif", "*.zip", "*.rar"):
                pop_raster += [str(p) for p in d.rglob(pat)]
    if not pop_raster:
        gaps.append({
            "item": "长江经济带 100m 人口密度栅格（2000-2020）",
            "reason": "原始数据目录只有数据文档(.doc)与缩略图(.jpg)，没有栅格文件",
            "action": "登录 geodata.cn → 打开数据集页面 → 加入数据订单 → 审核通过后下载栅格，放入 原始数据/geodata_长江经济带100m人口密度_2000-2020/",
        })
    else:
        notes.append(
            "人口密度：已下载 2000/2005/2010/2015/2020 五期 RAR 分卷"
            "（原始数据/长江经济带 100m 人口密度/），本次清洗脚本尚未解压/裁剪，"
            "不在 清洗后的数据 内；2025 年不在该数据集范围。"
        )

    manifest = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "script": str(SCRIPT),
        "glc_class_legend": GLC_LEGEND,
        "boundary": {
            "source": BOUNDARY_FILE.name,
            "crs": "EPSG:4490",
            "bounds": [round(v, 6) for v in geom.bounds],
            "area_km2_epsg4527": round(area_km2, 1),
            "note": "重庆市行政区划可视化.geojson（单要素 MultiPolygon，边界为可视化级精度，正式成果建议换用官方行政边界）",
        },
        "target_grid": {
            "crs": "EPSG:4490", "resolution_deg": RES,
            "width": width, "height": height,
            "transform": [dst_transform.a, dst_transform.b, dst_transform.c,
                          dst_transform.d, dst_transform.e, dst_transform.f],
        },
        "outputs": outputs,
        "gaps": gaps,
        "notes": notes,
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / "清洗日志.txt").write_text("\n".join(LOG), encoding="utf-8")
    log("=" * 70)
    log(f"清洗完成，用时 {time.time() - t0:.1f}s；输出目录: {OUT}")
    print("MANIFEST:", OUT / "manifest.json")


if __name__ == "__main__":
    main()
