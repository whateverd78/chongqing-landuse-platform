# -*- coding: utf-8 -*-
import sys, zipfile, tempfile, glob, os
from pathlib import Path
import numpy as np, rasterio
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
base = Path(r"D:\32455\Users\32455\Documents\HomeWork\27毕业设计\data\原始数据\CNLUCC")
# 2020
p2020 = base / "_extracted" / "2020年" / "ld2020"
with rasterio.open(p2020) as ds:
    a = ds.read(1)
    print("2020", ds.width, ds.height, int(((a > 0) & (a != 255)).sum()))
# 1980-2015 zip
z = zipfile.ZipFile(base / "AtomGit镜像_CNLUCC_1km_1980-2015.zip")
tmp = Path(tempfile.mkdtemp(prefix="cnlucc_"))
for n in z.namelist():
    if n.endswith("w001001.adf"):
        z.extract(n, tmp)
        # extract sibling header files for this grid directory
        d = Path(n).parent
        for m in z.namelist():
            if Path(m).parent == d:
                z.extract(m, tmp)
        grid = tmp / d
        with rasterio.open(grid) as ds:
            a = ds.read(1)
            print(d.as_posix(), ds.width, ds.height, int(((a > 0) & (a != 255)).sum()))
