# -*- coding: utf-8 -*-
"""精度评价：混淆矩阵、总体精度、Kappa，并与任务书硬指标比对。

流程：
1. 读取 ``val.geojson`` 验证样本与六期分类栅格 ``{epoch}_landuse.tif``；
2. 逐期在验证点位置提取预测地类，与真值计算混淆矩阵；
3. 输出总体精度（Overall Accuracy）与 Kappa，比对 ``ACCURACY_TARGETS``
   （总体精度 ≥0.85、Kappa ≥0.80），逐期给出「达标/未达标」结论；
4. 结果写 ``data/results/accuracy.json`` 与 ``accuracy.md``。

数据缺失即退出，绝不编造精度。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import numpy as np
import rasterio
from sklearn.metrics import accuracy_score, cohen_kappa_score, confusion_matrix

from common.io import (
    ACCURACY_TARGETS,
    CLASS_CODES,
    CLASS_NAMES,
    CRS_GEO,
    EPOCHS,
    ensure_dir,
    load_config,
    require,
    sample_points_xy,
)


def _predict_at_points(raster_path: Path, gdf) -> np.ndarray:
    """在验证点位置取分类栅格的预测地类编码。"""
    with rasterio.open(raster_path) as src:
        arr = src.read(1)
        transform = src.transform
        nodata = src.nodata
    gdf = gdf.to_crs(CRS_GEO)
    rows_cols = sample_points_xy(gdf, transform)
    h, w = arr.shape
    preds = []
    for r, c in rows_cols:
        if 0 <= r < h and 0 <= c < w:
            v = arr[r, c]
            preds.append(int(v) if (nodata is None or v != nodata) else -1)
        else:
            preds.append(-1)
    return np.asarray(preds, dtype=np.int64)


def main() -> None:
    cfg = load_config()
    samples_dir = Path(cfg["paths"]["samples"]).parent
    val_path = require(samples_dir / "val.geojson", "先运行 01_preprocess/build_samples.py")
    classified_dir = Path(cfg["paths"]["classified_dir"])

    import geopandas as gpd

    val_gdf = gpd.read_file(val_path)
    y_true = val_gdf["class"].astype(int).to_numpy()

    results = []
    for epoch in EPOCHS:
        raster_path = require(
            classified_dir / f"{epoch}_landuse.tif", "先运行 02_classification/train_rf.py"
        )
        y_pred = _predict_at_points(raster_path, val_gdf)
        valid = (y_pred != -1) & np.isin(y_true, CLASS_CODES)
        if valid.sum() == 0:
            raise SystemExit(
                f"数据缺口：{epoch} 期验证点与分类栅格无有效重叠，检查栅格范围与样本坐标，"
                f"获取方式见 docs/01_数据下载指南.md"
            )
        yt, yp = y_true[valid], y_pred[valid]
        cm = confusion_matrix(yt, yp, labels=CLASS_CODES)
        oa = float(accuracy_score(yt, yp))
        kappa = float(cohen_kappa_score(yt, yp))
        results.append(
            {
                "epoch": epoch,
                "overall_accuracy": round(oa, 4),
                "kappa": round(kappa, 4),
                "oa_pass": oa >= ACCURACY_TARGETS["overall_accuracy"],
                "kappa_pass": kappa >= ACCURACY_TARGETS["kappa"],
                "confusion_matrix": cm.tolist(),
            }
        )
        print(
            f"{epoch}: OA={oa:.4f} Kappa={kappa:.4f} "
            f"OA{'达标' if oa >= ACCURACY_TARGETS['overall_accuracy'] else '未达标'} / "
            f"Kappa{'达标' if kappa >= ACCURACY_TARGETS['kappa'] else '未达标'}"
        )

    result_dir = ensure_dir(Path(cfg["paths"]["result_dir"]))
    json_out = result_dir / "accuracy.json"
    json_out.write_text(
        json.dumps({"targets": ACCURACY_TARGETS, "labels": CLASS_CODES, "results": results},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # 生成 markdown 报告
    lines = ["# 分类精度评价报告", "", f"目标：总体精度 ≥ {ACCURACY_TARGETS['overall_accuracy']}，"
             f"Kappa ≥ {ACCURACY_TARGETS['kappa']}", "", "| 时相 | 总体精度 | Kappa | 总体精度达标 | Kappa达标 |", "|---|---|---|---|---|"]
    for r in results:
        lines.append(
            f"| {r['epoch']} | {r['overall_accuracy']:.4f} | {r['kappa']:.4f} "
            f"| {'✅' if r['oa_pass'] else '❌'} | {'✅' if r['kappa_pass'] else '❌'} |"
        )
    md_out = result_dir / "accuracy.md"
    md_out.write_text("\n".join(lines), encoding="utf-8")

    print(f"精度报告：{json_out}、{md_out}")


if __name__ == "__main__":
    main()
