# -*- coding: utf-8 -*-
"""土地利用动态度：单一动态度与综合动态度。

公式（王秀兰、包玉海 1999，《土地利用动态变化研究方法探讨》）：
- 单一动态度  K_i = (U_{i,b} − U_{i,a}) / U_{i,a} / T × 100%
  其中 U_{i,a}/U_{i,b} 为第 i 类在研究期初/期末面积，T 为时间间隔（年）。
- 综合动态度  LC = Σ_i |ΔU_i| / (2 · Σ_i U_{i,a}) / T × 100%
  其中 ΔU_i = U_{i,b} − U_{i,a} 为第 i 类净变化面积，Σ U_{i,a} 为研究期初总面积。

面积统计在 CGCS2000 高斯-克吕格（EPSG:4527）下计算。数据缺失即退出，绝不编造动态度。
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # analysis 目录

import pandas as pd

from common.io import (
    CLASS_CODES,
    CLASS_NAMES,
    EPOCHS,
    class_areas_ha,
    ensure_dir,
    load_config,
    require,
)


def _epoch_areas(cfg: dict, epoch: int) -> dict[int, float]:
    """某期各地类面积（公顷）。"""
    r = require(
        Path(cfg["paths"]["classified_dir"]) / f"{epoch}_landuse.tif",
        "先运行 02_classification/train_rf.py",
    )
    return class_areas_ha(r, CLASS_CODES)


def _dynamic_degree(a: float, b: float, years: int) -> float:
    """单一动态度 K（%），a=期初面积，b=期末面积。"""
    if a == 0:
        return float("nan")
    return (b - a) / a / years * 100.0


def main() -> None:
    cfg = load_config()
    result_dir = ensure_dir(Path(cfg["paths"]["result_dir"]) / "dynamic_degree")

    areas_by_epoch: dict[int, dict[int, float]] = {}
    for epoch in EPOCHS:
        areas_by_epoch[epoch] = _epoch_areas(cfg, epoch)

    # 相邻区间 + 首末期
    intervals = [(EPOCHS[i], EPOCHS[i + 1]) for i in range(len(EPOCHS) - 1)]
    intervals.append((EPOCHS[0], EPOCHS[-1]))

    summary_rows = []
    for t1, t2 in intervals:
        a_map, b_map = areas_by_epoch[t1], areas_by_epoch[t2]
        T = t2 - t1
        total_a = sum(a_map.values())
        # 单一动态度（每类）
        k_rows = []
        sum_abs_delta = 0.0
        for c in CLASS_CODES:
            ua, ub = a_map.get(c, 0.0), b_map.get(c, 0.0)
            k = _dynamic_degree(ua, ub, T)
            sum_abs_delta += abs(ub - ua)
            k_rows.append(
                {"地类": CLASS_NAMES[c], "编码": c, "期初面积(ha)": round(ua, 2),
                 "期末面积(ha)": round(ub, 2), "单一动态度K(%)": round(k, 4) if k == k else None}
            )
        # 综合动态度
        lc = (sum_abs_delta / (2.0 * total_a) / T * 100.0) if total_a else float("nan")

        kdf = pd.DataFrame(k_rows)
        kdf.to_csv(result_dir / f"single_{t1}_{t2}.csv", index=False, encoding="utf-8-sig")
        summary_rows.append({"期初": t1, "期末": t2, "间隔年T": T,
                             "综合动态度LC(%)": round(lc, 4)})
        print(f"=== {t1}→{t2}（T={T}）综合动态度 LC = {lc:.4f}% ===")
        print(kdf.to_string(index=False))

    pd.DataFrame(summary_rows).to_csv(
        result_dir / "comprehensive.csv", index=False, encoding="utf-8-sig"
    )
    print(f"结果目录：{result_dir}")


if __name__ == "__main__":
    main()
