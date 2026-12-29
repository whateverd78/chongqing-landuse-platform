# -*- coding: utf-8 -*-
"""校验解压后的人口密度 2000 与夜间灯光、CNLUCC 元数据。"""
import sys
import glob

import numpy as np
import rasterio

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# 人口密度 2000
cands = glob.glob(r"data\原始数据\长江经济带 100m 人口密度\_extracted\2000\**\*.tif", recursive=True)
print("人口密度 2000 解出文件:", [c.replace('\\', '/').split('/')[-1] for c in cands])
if cands:
    with rasterio.open(cands[0]) as ds:
        print("  crs:", ds.crs)
        print("  shape:", ds.height, ds.width, "dtype:", ds.dtypes[0], "nodata:", ds.nodata)
        print("  res:", ds.res, "bounds:", ds.bounds)
        a = ds.read(1, window=((0, 2000), (0, 2000)))
        print("  抽样 min/max:", float(a.min()), float(a.max()))
