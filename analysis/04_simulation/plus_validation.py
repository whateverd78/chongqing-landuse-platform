# -*- coding: utf-8 -*-
"""T4f：PLUS 回测验证（2015→2020 标定，2020→2025 预测）Kappa 报告。

说明（非正式版）：
- 用 2015→2020 变化像元训练 LEAS，2020 为基期，推演 2025，再与 T3 2025 分类逐像元比较；
- 因子只有一套现状因子（人口/GDP/夜光等并非严格逐年），且 T3 分类本身精度未达标，
  因此回测 Kappa 只能作为非正式参考，不能替代正式精度验收；
- 结果绝不编造，Kappa<0.75 时如实写未达标。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import rasterio
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, cohen_kappa_score, confusion_matrix

from common.io import CLASS_CODES, CRS_GEO, ensure_dir, load_config, require, write_raster
from plus_model import (_BUILTUP, _factor_paths, _read_stack_aligned,
                        _leas_builtup_probability, _cars_simulate)


def main():
    cfg = load_config()
    cls_dir = Path(cfg["paths"]["classified_dir"])
    sim_dir = ensure_dir(Path(cfg["paths"]["result_dir"]) / "simulation")
    sim_cfg = cfg["simulation"]
    seed = int(sim_cfg["random_seed"])

    with rasterio.open(require(cls_dir / "2025_landuse.tif", "T3 2025")) as s:
        actual25 = s.read(1)
        transform, crs = s.transform, s.crs
    with rasterio.open(require(cls_dir / "2020_landuse.tif", "T3 2020")) as s:
        base = s.read(1)
    with rasterio.open(require(cls_dir / "2015_landuse.tif", "T3 2015")) as s:
        calib = s.read(1)
    valid = np.isin(base, CLASS_CODES) & np.isin(calib, CLASS_CODES)
    changed = valid & (base != calib)
    ids = [1, 2, 3, 4, 5, 6, 7]
    factor_stack = _read_stack_aligned(
        [require(_factor_paths(cfg)[f], f"因子 {f}") for f in ids],
        base.shape, transform, 255,
    )
    X = factor_stack.transpose(1, 2, 0).reshape(-1, len(ids))[changed.ravel()]
    y = base.ravel()[changed.ravel()]
    max_train = int(sim_cfg.get("leas_max_train", 250000))
    n_changed = int(changed.sum())
    if len(y) > max_train:
        rng = np.random.default_rng(seed)
        pick = rng.choice(len(y), size=max_train, replace=False)
        X, y = X[pick], y[pick]
        print(f"T4f LEAS 训练抽样：{max_train}/{n_changed}", flush=True)
    n_train = int(len(y))
    print(f"T4f 变化像元 {n_changed}; 训练 {n_train}", flush=True)
    clf = RandomForestClassifier(
        n_estimators=int(sim_cfg.get("leas_n_estimators", 120)),
        max_depth=sim_cfg.get("leas_max_depth", 18),
        min_samples_leaf=int(sim_cfg.get("leas_min_samples_leaf", 10)),
        random_state=seed, n_jobs=-1,
    )
    clf.fit(X, y)
    hist_gain = int(((base == _BUILTUP) & (calib != _BUILTUP) & valid).sum())
    del X, y, calib, changed
    p = _leas_builtup_probability(factor_stack, clf)
    del factor_stack, clf
    demand = int(hist_gain * (2025 - 2020) / (2020 - 2015))
    sim = _cars_simulate(
        base, p, demand, int(sim_cfg["iterations"]), seed, {}, 255,
        int(sim_cfg["neighborhood"]),
    )
    out = sim_dir / "validation_2025.tif"
    write_raster(out, sim.astype(np.uint8), transform, CRS_GEO, nodata=255, dtype="uint8")
    ev = valid & (actual25 != 255)
    yt = actual25[ev].astype(int)
    yp = sim[ev].astype(int)
    oa = float(accuracy_score(yt, yp))
    kappa = float(cohen_kappa_score(yt, yp))
    cm = confusion_matrix(yt, yp, labels=CLASS_CODES)
    result = {
        "method": "2015→2020 标定 LEAS，2020→2025 CARS 回测；因子为现状一套，非严格逐年",
        "base_year": 2020, "calib_year": 2015, "target_year": 2025,
        "changed_pixels": n_changed, "training_samples": n_train,
        "hist_builtup_gain_2015_2020": hist_gain,
        "predicted_builtup_gain_2020_2025": int(((sim == _BUILTUP) & (base != _BUILTUP) & valid).sum()),
        "overall_accuracy": round(oa, 4), "kappa": round(kappa, 4),
        "target_kappa": 0.75, "kappa_pass": bool(kappa >= 0.75),
        "labels": CLASS_CODES, "confusion_matrix": cm.tolist(),
        "status": "非正式/演示：T3 精度未达标、T2b 类别失衡、因子非逐年；回测仅参考",
    }
    (sim_dir / "validation_2025_report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    md = [
        "# T4f PLUS 回测验证报告（非正式）", "",
        f"- 标定：2015→2020 变化像元 {n_changed}，训练抽样 {max_train}",
        f"- 回测：2020 基期 → 2025，预测建设用地新增 {result['predicted_builtup_gain_2020_2025']} 像元（历史 2015→2020 新增 {hist_gain} 像元）",
        f"- 总体精度：{oa:.4f}；Kappa：{kappa:.4f}；目标 Kappa≥0.75：{'达标' if result['kappa_pass'] else '未达标'}",
        "", "> 这是非正式回测：T3 六期精度本身未达任务书目标，T2b 草地/未利用地样本失衡，且 7 因子只有一套现状数据；不得当作正式精度验收。",
    ]
    (sim_dir / "validation_2025_report.md").write_text("\n".join(md), encoding="utf-8")
    print(f"T4f OA={oa:.4f} Kappa={kappa:.4f} pass={result['kappa_pass']}", flush=True)


if __name__ == "__main__":
    main()
