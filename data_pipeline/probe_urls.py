# -*- coding: utf-8 -*-
"""官方链接连通性探测（短超时，仅记 HTTP 状态，不下载内容）。"""
import json
import sys

import urllib.request

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

urls = [
    ("ASTER GDEM V3 LPDAAC", "https://lpdaac.usgs.gov/products/astgtmv003/"),
    ("Earthdata Search ASTGTM", "https://search.earthdata.nasa.gov/search?q=ASTGTM"),
    ("Copernicus Data Space", "https://dataspace.copernicus.eu/"),
    ("EOG DMSP", "https://eogdata.mines.edu/products/dmsp/"),
    ("EOG VNL", "https://eogdata.mines.edu/products/vnl/"),
    ("GlobeLand30", "http://www.globallandcover.com/"),
    ("RESDC CNLUCC DOI", "https://www.resdc.cn/DOI/DOI.aspx?DOIID=201"),
    ("RESDC GDP DOI", "https://www.resdc.cn/DOI/DOI.aspx?DOIid=33"),
    ("RESDC 2025 LUCC", "https://www.resdc.cn/data.aspx?DATAID=360"),
    ("TPDC CNLUCC", "https://data.tpdc.ac.cn/en/data/a75843b4-6591-4a69-a5e4-6f94099ddc2d"),
    ("AtomGit 镜像", "https://atomgit.com/open-source-toolkit/0b97a"),
    ("ScienceDB SSP DOI", "https://doi.org/10.57760/sciencedb.01683"),
    ("ScienceDB 数据页", "https://www.scidb.cn/detail?dataSetId=01683"),
    ("geodata 人口密度", "https://www.geodata.cn/main/face_science_detail?guid=179778756881034"),
    ("geodata GDP 1995-2019", "https://www.geodata.cn/main/face_science_detail?guid=41806642099779"),
    ("geodata GDP 2019/2020", "https://www.geodata.cn/main/face_science_detail?guid=214990761183018"),
    ("geodata 首页", "https://www.geodata.cn"),
    ("Geofabrik 重庆", "https://download.geofabrik.de/asia/china/chongqing/"),
    ("Zenodo CLCD DOI", "https://doi.org/10.5281/zenodo.18180184"),
    ("Zenodo CLCD 记录页", "https://zenodo.org/records/18180184"),
    ("DataV 重庆边界", "https://geo.datav.aliyun.com/areas_v3/bound/500000_full.json"),
    ("天地图 云资源中心", "https://cloudcenter.tianditu.gov.cn/dataSource"),
    ("天地图 LBS", "https://lbs.tianditu.gov.cn/"),
    ("天地图 目录服务", "https://mulu.tianditu.gov.cn/"),
    ("全国地理信息资源目录服务系统", "https://www.webmap.cn/main.do?method=index3"),
    ("Planetary Computer Landsat", "https://planetarycomputer.microsoft.com/dataset/landsat-c2-l2"),
    ("USGS EarthExplorer", "https://earthexplorer.usgs.gov/"),
    ("Geofabrik 亚洲首页", "https://download.geofabrik.de/asia/"),
]

results = []
for name, url in urls:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    status = None
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            status = r.status
    except urllib.error.HTTPError as e:
        status = e.code
    except Exception as e:
        status = f"ERR {type(e).__name__}: {str(e)[:80]}"
    print(f"{name}\t{status}\t{url}")
    results.append({"name": name, "url": url, "status": status})

json.dump(results, open("code/docs/_url_probe.json", "w", encoding="utf-8"),
          ensure_ascii=False, indent=2)
print("PROBE_DONE")
