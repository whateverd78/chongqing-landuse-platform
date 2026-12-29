# -*- coding: utf-8 -*-
import sys, json, tempfile, subprocess, glob
from pathlib import Path
import rasterio
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
exe = r"C:\Program Files\NVIDIA Corporation\NVIDIA App\7z.exe"
base = Path(r"D:\32455\Users\32455\Documents\HomeWork\27毕业设计\data\原始数据\中国夜间灯光")
res = {}
def count_grid(p):
    with rasterio.open(p) as ds:
        a = ds.read(1, masked=True)
        return {"w": ds.width, "h": ds.height, "valid": int(a.count()), "total": ds.width*ds.height, "dtype": str(ds.dtypes[0]), "nodata": ds.nodata}
# DMSP2000 existing
p = base / "_extracted" / "DMSP2000" / "dmsp2000"
res["DMSP2000"] = count_grid(p); print("DMSP2000", res["DMSP2000"], flush=True)
tmp = Path(tempfile.mkdtemp(prefix="night_"))
for name in ["DMSP2005", "DMSP2010", "NPP2015", "NPP2020"]:
    arc = base / (name + ".rar")
    out = tmp / name
    subprocess.run([exe, "x", str(arc), f"-o{out}", "-y"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    grids = [Path(x) for x in out.rglob("*") if x.is_dir() and (x / "hdr.adf").exists()]
    print(name, "grids", [g.as_posix() for g in grids], flush=True)
    if grids:
        res[name] = count_grid(grids[0]); print(name, res[name], flush=True)
Path(r"D:\32455\Users\32455\Documents\HomeWork\27毕业设计\data\清洗脚本\夜间灯光量统计.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
print("WROTE 夜间灯光量统计.json")
