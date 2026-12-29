# -*- coding: utf-8 -*-
"""探查基础地理信息 GDB 图层（允许完整权限解压到临时目录）。"""
import glob, os, zipfile, tempfile
import pyogrio

RAW = r"D:\32455\Users\32455\Documents\HomeWork\27毕业设计\data\原始数据"
outer = os.path.join(RAW, "重庆地区块公共版基础地理信息数据.zip")
tmp = tempfile.mkdtemp(prefix="gdb_inspect_")
with zipfile.ZipFile(outer) as zf:
    zf.extractall(tmp)
for inner_zip in glob.glob(os.path.join(tmp, "*.zip")):
    with zipfile.ZipFile(inner_zip) as z2:
        z2.extractall(tmp)

for gdb in sorted(glob.glob(os.path.join(tmp, "*.gdb"))):
    print("==== gdb:", os.path.basename(gdb))
    try:
        layers = pyogrio.list_layers(gdb)
        print("layers:", layers)
        for lay, geom in layers:
            try:
                info = pyogrio.read_info(gdb, layer=lay)
                print(f"-- layer={lay} | geom={geom} | features={info.get('features')} | crs={info.get('crs')}")
                print("   fields:", list(info.get("fields", [])))
                print("   dtypes:", list(info.get("dtypes", [])))
                print("   bounds:", info.get("total_bounds"))
            except Exception as e:
                print(f"-- layer={lay} ERR {type(e).__name__}: {str(e)[:160]}")
    except Exception as e:
        print("list_layers ERR", type(e).__name__, str(e)[:200])
print("TMP:", tmp)
