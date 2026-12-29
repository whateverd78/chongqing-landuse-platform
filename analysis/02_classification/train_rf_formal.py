# -*- coding: utf-8 -*-
"""正式版六期随机森林分类（T3）—窗口化特征读取，避免全幅 12 特征 OOM。

特点：
- 不落地六期全量 Landsat/indices 特征文件；按块读取 Landsat 6 波段，现场计算
  NDVI/NDBI/NDWI，再拼 DEM、坡度、夜光；
- 每块约 256 行，内存只保留当前块（12 × 257 × 17653 × 4B ≈ 217 MB）；
- 训练样本必须来自 T2b 人工核验后的 samples.geojson（未完成 T2b 绝不运行正式训练）；
- 2025 夜光用 nightlight_2025.tif（其来源是 2020 最近可用时相，需在论文注明）。
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import joblib
import numpy as np
import rasterio
from rasterio.windows import Window
from sklearn.ensemble import RandomForestClassifier

from common.io import EPOCHS, CLASS_CODES, load_config, require, write_raster

NODATA = -9999.0
BLOCK_ROWS = 256
FEATURE_NAMES = ["blue", "green", "red", "nir", "swir1", "swir2", "ndvi", "ndbi", "ndwi", "dem", "slope", "nightlight"]


def _clean(a, nodata):
    a = a.astype(np.float32)
    bad = ~np.isfinite(a) | (a <= -1000)
    if nodata is not None:
        bad |= a == nodata
    a[bad] = np.nan
    return a


def _features(landsat, dem, slope, nightlight, window=None):
    """返回 12 个特征数组（shape (12, h, w)）及有效掩膜。window=None 表示单点窗口。"""
    if window is None:
        b = landsat.read([1, 2, 3, 4, 5, 6])
        d = dem.read(1)
        s = slope.read(1)
        n = nightlight.read(1)
    else:
        b = landsat.read([1, 2, 3, 4, 5, 6], window=window)
        d = dem.read(1, window=window)
        s = slope.read(1, window=window)
        n = nightlight.read(1, window=window)
    blue, green, red, nir, swir1, swir2 = [_clean(b[i], -9999.0) for i in range(6)]
    dema = _clean(d, dem.nodata)
    slopea = _clean(s, slope.nodata)
    nla = _clean(n, nightlight.nodata)
    eps = 1e-6
    ndvi = (nir - red) / (nir + red + eps)
    ndbi = (swir1 - nir) / (swir1 + nir + eps)
    ndwi = (green - nir) / (green + nir + eps)
    feats = np.stack([blue, green, red, nir, swir1, swir2, ndvi, ndbi, ndwi, dema, slopea, nla], axis=0).astype(np.float32)
    valid = np.all(np.isfinite(feats), axis=0)
    return feats, valid


def _point_features(landsat, dem, slope, nightlight, gdf):
    rows, labels = [], []
    for rec in gdf.to_dict("records"):
        row, col = landsat.index(float(rec["lng"]), float(rec["lat"]))
        if row < 0 or col < 0 or row >= landsat.height or col >= landsat.width:
            continue
        feats, valid = _features(landsat, dem, slope, nightlight, Window(col, row, 1, 1))
        if valid[0, 0] and np.all(np.isfinite(feats[:, 0, 0])):
            rows.append(feats[:, 0, 0])
            labels.append(int(rec["class"]))
    return np.asarray(rows, dtype=np.float32), np.asarray(labels, dtype=np.int64)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="只抽取训练点特征，不训练、不写分类结果")
    ap.add_argument("--max-train", type=int, default=0, help="调试用；0 表示全部训练样本")
    ap.add_argument("--epochs", default="", help="只处理指定年份，逗号分隔；如 2000,2005")
    ap.add_argument("--skip-existing", action="store_true", help="已有完整分类栅格和模型的年份跳过，便于中断后续跑")
    args = ap.parse_args()

    import geopandas as gpd

    cfg = load_config()
    samples = Path(cfg["paths"]["samples"])
    train_path = require(samples.parent / "train.geojson", "T2b 人工核验后先用 build_samples.py 生成 train/val")
    val_path = require(samples.parent / "val.geojson", "T2b 人工核验后先用 build_samples.py 生成 train/val")
    train = gpd.read_file(train_path).to_crs("EPSG:4490")
    val = gpd.read_file(val_path).to_crs("EPSG:4490")
    if args.max_train and len(train) > args.max_train:
        train = train.iloc[: args.max_train]
    print(f"训练 {len(train)} / 验证 {len(val)} 条；注意：必须已经过 T2b 人工核验", flush=True)

    clean = Path(cfg["paths"]["cleaned_root"])
    factors = Path(cfg["paths"]["factors_dir"])
    dem_path = require(cfg["paths"]["dem_mosaic"], "T3 需要 DEM")
    slope_path = require(cfg["paths"]["slope"], "T3 需要坡度")
    classified_dir = Path(cfg["paths"]["classified_dir"])
    classified_dir.mkdir(parents=True, exist_ok=True)
    model_dir = Path(cfg["paths"]["processed_root"]) / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    rf_params = {
        "n_estimators": cfg["classification"]["n_estimators"],
        "max_depth": cfg["classification"]["max_depth"],
        "random_state": cfg["classification"]["random_state"],
        "n_jobs": -1,
    }

    selected = [int(x) for x in args.epochs.split(",") if x.strip()] if args.epochs else EPOCHS
    for epoch in selected:
        out_path = classified_dir / f"{epoch}_landuse.tif"
        model_path = model_dir / f"rf_formal_{epoch}.joblib"
        done_path = model_dir / f"rf_formal_{epoch}.done"
        if args.skip_existing and done_path.exists() and out_path.exists() and model_path.exists():
            print(f"=== {epoch}: 已存在完整产物，跳过 ===", flush=True)
            continue
        land_path = clean / "Landsat" / f"Landsat_{epoch}_重庆_30m.tif"
        nl_path = factors / f"nightlight_{epoch}.tif"
        require(land_path, f"Landsat {epoch}")
        require(nl_path, f"夜光 {epoch}")
        with rasterio.open(land_path) as landsat, rasterio.open(dem_path) as dem, \
             rasterio.open(slope_path) as slope, rasterio.open(nl_path) as nl:
            X, y = _point_features(landsat, dem, slope, nl, train)
            print(f"=== {epoch}: 可用训练特征 {len(X)} / {len(train)} ===", flush=True)
            if len(X) < 50 or len(set(y.tolist())) < 2:
                raise SystemExit(f"数据缺口：{epoch} 期训练特征不足（{len(X)}），不能训练；检查样本/栅格覆盖")
            if args.dry_run:
                print("dry-run：抽到特征", X.shape, "特征范围", float(np.nanmin(X)), float(np.nanmax(X)), flush=True)
                continue
            clf = RandomForestClassifier(**rf_params)
            clf.fit(X, y)
            joblib.dump(clf, model_path)
            with rasterio.open(land_path) as landsat2:
                h, w = landsat2.height, landsat2.width
                profile = {
                    "driver": "GTiff", "height": h, "width": w, "count": 1,
                    "dtype": "uint8", "crs": landsat2.crs, "transform": landsat2.transform,
                    "nodata": 255, "compress": "lzw", "tiled": True,
                    "blockxsize": 512, "blockysize": 512, "BIGTIFF": "IF_SAFER",
                }
                with rasterio.open(out_path, "w", **profile) as out:
                    for r0 in range(0, h, BLOCK_ROWS):
                        r1 = min(h, r0 + BLOCK_ROWS)
                        win = Window(0, r0, w, r1 - r0)
                        feats, valid = _features(landsat2, dem, slope, nl, win)
                        pred = np.full((r1 - r0, w), 255, dtype=np.uint8)
                        if np.any(valid):
                            block = feats[:, valid].T
                            pred[valid] = clf.predict(block).astype(np.uint8)
                        out.write(pred, 1, window=win)
                        if (r0 // BLOCK_ROWS) % 10 == 0:
                            print(f"  {epoch} rows {r0}-{r1}/{h}", flush=True)
            done_path.write_text(f"epoch={epoch}; samples={len(X)}; completed_at={time.strftime('%Y-%m-%d %H:%M:%S')}\n", encoding="utf-8")
            print(f"输出 {out_path}；完成标记 {done_path}", flush=True)


if __name__ == "__main__":
    main()
