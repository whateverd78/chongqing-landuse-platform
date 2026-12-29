# -*- coding: utf-8 -*-
"""随机森林土地利用分类：按 config 特征集训练，输出六期 ``{epoch}_landuse.tif``。

流程：
1. 读取 ``train.geojson``/``val.geojson`` 样本（由 01_preprocess/build_samples.py 产出）；
2. 对每一期（2000…2025），按 config ``classification.features`` 收集特征栅格
   （Landsat 波段 + 指数 + 地形 + 夜间灯光 + POI 密度），逐一守卫存在性；
3. 在样本点位置提取特征值，训练 ``RandomForestClassifier``；
4. 全栅格预测，写出该期 30m 分类栅格（EPSG:4490，地类编码 10/20/30/40/50/60）。

文献依据：随机森林（Breiman 2001）为土地利用/覆被分类的主流非参数方法。
数据缺失即退出，绝不生成假分类结果。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import joblib
import numpy as np
import rasterio
from sklearn.ensemble import RandomForestClassifier

from common.io import (
    CLASS_CODES,
    CRS_GEO,
    EPOCHS,
    ensure_dir,
    load_config,
    require,
    sample_points_xy,
    write_raster,
)

# config 特征集中属于「波段」与「指数」的集合，用于决定路径组织方式
_BANDS = {"blue", "green", "red", "nir", "swir1", "swir2"}
_INDICES = {"ndvi", "ndbi", "ndwi"}


def _feature_paths(cfg: dict, epoch: int) -> dict[str, Path]:
    """按 config 特征清单解析每个特征栅格路径（相对 processed_root/约定子目录）。"""
    proc = Path(cfg["paths"]["processed_root"])
    factors_dir = Path(cfg["paths"]["factors_dir"])
    paths: dict[str, Path] = {}
    for f in cfg["classification"]["features"]:
        if f in _BANDS:
            paths[f] = proc / "landsat" / str(epoch) / f"{f}.tif"
        elif f in _INDICES:
            paths[f] = proc / "indices" / str(epoch) / f"{f}.tif"
        elif f == "dem":
            paths[f] = Path(cfg["paths"]["dem_mosaic"])
        elif f == "slope":
            paths[f] = Path(cfg["paths"]["slope"])
        elif f in ("nightlight", "poi_density"):
            # 时间变化因子优先取分时相，否则回退到单一因子栅格
            ep = factors_dir / f"{f}_{epoch}.tif"
            paths[f] = ep if ep.exists() else factors_dir / f"{f}.tif"
        else:
            raise SystemExit(f"配置错误：未知特征 {f!r}")
    return paths


def _read_stack(feature_paths: dict[str, Path]):
    """读取全部特征为 (n_features, h, w) 数组 + 参考 transform/crs/nodata。

    要求所有特征栅格与首个栅格网格对齐（同 shape/transform），否则退出。
    使用预分配 float32 数组，避免“列表 + stack 拷贝”导致的双倍内存峰值。
    """
    names = []
    ref_transform = ref_crs = ref_nodata = None
    ref_shape = None
    stack = None
    for i, (name, p) in enumerate(feature_paths.items()):
        require(p, f"特征 {name}")
        with rasterio.open(p) as src:
            arr = src.read(1).astype(np.float32)
            if ref_shape is None:
                ref_shape = arr.shape
                ref_transform = src.transform
                ref_crs = src.crs
                ref_nodata = src.nodata
                stack = np.empty((len(feature_paths), *ref_shape), dtype=np.float32)
            elif arr.shape != ref_shape:
                raise SystemExit(
                    f"数据缺口：特征 {name} 网格与其余特征不一致（{arr.shape} vs {ref_shape}），"
                    f"需统一重采样到 30m 同一网格，见 docs/01_数据下载指南.md"
                )
            if src.nodata is not None:
                arr[arr == src.nodata] = np.nan
        stack[i] = arr
        names.append(name)
    return stack, names, ref_transform, ref_crs, ref_nodata


def _extract_at_points(stack, transform, gdf, label_col="class"):
    """在点位置提取特征矩阵 X 与标签 y（投影到栅格 CRS 后取行列）。"""
    gdf = gdf.to_crs(CRS_GEO)
    rows_cols = sample_points_xy(gdf, transform)
    h, w = stack.shape[1], stack.shape[2]
    X, y = [], []
    for (r, c), lab in zip(rows_cols, gdf[label_col]):
        if 0 <= r < h and 0 <= c < w:
            feat = stack[:, r, c]
            if np.all(np.isfinite(feat)):
                X.append(feat)
                y.append(int(lab))
    if not X:
        raise SystemExit(
            "数据缺口：样本点与特征栅格无有效重叠像元，检查样本坐标与栅格投影是否一致，"
            "获取方式见 docs/01_数据下载指南.md"
        )
    return np.asarray(X, dtype=np.float32), np.asarray(y, dtype=np.int64)


def _predict_full(stack, clf, chunk_rows: int = 256):
    """分块全栅格预测；任一特征为空的像元置 nodata(255)。

    分块只复制当前块的 (rows, cols, features) 数组，避免整幅 13 特征 × 1 亿像元
    同时生成 flat 拷贝；结果与一次性预测一致。
    """
    n_features, h, w = stack.shape
    pred = np.full((h, w), 255, dtype=np.uint8)
    for r0 in range(0, h, chunk_rows):
        r1 = min(h, r0 + chunk_rows)
        block = stack[:, r0:r1, :]
        valid = np.all(np.isfinite(block), axis=0)
        if not np.any(valid):
            continue
        flat = block.transpose(1, 2, 0).reshape(-1, n_features)
        out = pred[r0:r1]
        out[valid] = clf.predict(flat[valid.ravel()]).astype(np.uint8)
    return pred


def main() -> None:
    cfg = load_config()
    samples_dir = Path(cfg["paths"]["samples"]).parent
    train_path = require(samples_dir / "train.geojson", "先运行 01_preprocess/build_samples.py")
    require(samples_dir / "val.geojson", "先运行 01_preprocess/build_samples.py")

    import geopandas as gpd

    train_gdf = gpd.read_file(train_path)

    rf_params = {
        "n_estimators": cfg["classification"]["n_estimators"],
        "max_depth": cfg["classification"]["max_depth"],
        "random_state": cfg["classification"]["random_state"],
        "n_jobs": -1,
    }

    classified_dir = ensure_dir(Path(cfg["paths"]["classified_dir"]))
    model_dir = ensure_dir(Path(cfg["paths"]["processed_root"]) / "models")

    for epoch in EPOCHS:
        print(f"=== 训练与分类 {epoch} 期 ===")
        feature_paths = _feature_paths(cfg, epoch)
        stack, names, transform, crs, nodata = _read_stack(feature_paths)
        X, y = _extract_at_points(stack, transform, train_gdf)

        clf = RandomForestClassifier(**rf_params)
        clf.fit(X, y)
        print(f"  特征：{names}；训练样本：{len(y)}")

        pred = _predict_full(stack, clf)
        out = classified_dir / f"{epoch}_landuse.tif"
        write_raster(out, pred, transform, CRS_GEO, nodata=255, dtype="uint8")
        joblib.dump(clf, model_dir / f"rf_{epoch}.joblib")
        print(f"  输出：{out}")

    print("六期分类完成。")


if __name__ == "__main__":
    main()
