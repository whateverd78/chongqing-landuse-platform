# -*- coding: utf-8 -*-
"""生成后台“数据源 / 栅格资产 / 样本”本地快照，供无数据库时后台数据管理展示。"""
from __future__ import annotations
import json
import sys
from pathlib import Path

_MAIN = Path(__file__).resolve().parents[2]
_DATA = _MAIN.parent / "data" / "清洗后的数据"
OUT = _MAIN / "backend" / "app" / "static" / "admin"
OUT.mkdir(parents=True, exist_ok=True)

sources = [
    {"id": 1, "name": "Landsat 5/7/8/9 Collection 2 Level-2（六期）", "category": "影像", "source_url": "https://planetarycomputer.microsoft.com/dataset/landsat-c2-l2", "license": "USGS/NASA 公有领域；建议规范引用", "resolution": "30m×6波段", "time_range": "2000–2025（六期）", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/Landsat", "note": "六期分类主数据与真彩色展示"},
    {"id": 2, "name": "ASTER GDEM V3 30m", "category": "DEM", "source_url": "https://lpdaac.usgs.gov/products/astgtmv003/", "license": "NASA/LP DAAC 开放；请求引用", "resolution": "30m", "time_range": "V3（2019 发布）", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/DEM/重庆市_DEM_30m.tif", "note": "DEM 图层与 3D 地形"},
    {"id": 3, "name": "CLCD 2000–2025（30m）", "category": "参考地类", "source_url": "https://doi.org/10.5281/zenodo.18180184", "license": "CC BY 4.0；引用 Yang & Huang (2021)", "resolution": "30m，9类→六类", "time_range": "2000/2005/2010/2015/2020/2025", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/CLCD", "note": "CLCD 图层、3D 覆盖、参考统计"},
    {"id": 4, "name": "GlobeLand30 2000/2010/2020", "category": "参考地类", "source_url": "http://www.globallandcover.com/", "license": "注册申请；未经授权不得商业使用；引用 Chen et al. (2015)", "resolution": "30m，10类→六类", "time_range": "2000/2010/2020", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/地表覆盖", "note": "2D 参考、3D Globe 覆盖、交叉验证"},
    {"id": 5, "name": "长江经济带 100m 人口密度（2000–2020）", "category": "人口", "source_url": "https://www.geodata.cn/main/face_science_detail?guid=179778756881034", "license": "国家地球系统科学数据中心《数据使用声明》；DOI:10.12041/geodata.179778756881034.ver1.db", "resolution": "100m", "time_range": "2000–2020", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/人口密度", "note": "人口密度图层/因子"},
    {"id": 6, "name": "WorldPop 2025 China 100m R2025A", "category": "人口", "source_url": "https://hub.worldpop.org/geodata/summary?id=72927", "license": "CC BY 4.0；DOI:10.5258/SOTON/WP00839", "resolution": "3 arc-sec≈100m", "time_range": "2025（估算/alpha）", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "原始数据/WorldPop_2025", "note": "补 2025 人口密度；估算值，非普查"},
    {"id": 7, "name": "中国 GDP 空间分布公里网格数据集", "category": "社会经济", "source_url": "https://www.resdc.cn/DOI/DOI.aspx?DOIid=33", "license": "RESDC 引用规范；DOI:10.12078/2017121102", "resolution": "1km", "time_range": "2000–2020", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/GDP", "note": "GDP 实测密度图层/因子"},
    {"id": 8, "name": "ScienceDB SSP2 2025 GDP 投影", "category": "社会经济", "source_url": "https://doi.org/10.57760/sciencedb.01683", "license": "CC BY 4.0；引用姜彤等", "resolution": "1km", "time_range": "2025（SSP2 情景）", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/GDP/GDP_2025_SSP2_China_1km_2020price.tif", "note": "仅备查，非实测"},
    {"id": 9, "name": "CNLUCC 1980–2020（1km）", "category": "参考地类", "source_url": "https://www.resdc.cn/DOI/DOI.aspx?DOIID=201", "license": "RESDC 引用规范；DOI:10.12078/2026071401；2025 官方 VIP", "resolution": "1km", "time_range": "1980–2020（8期）", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/CNLUCC", "note": "2000–2020 五期已进入 2D 图层；2025 缺口"},
    {"id": 10, "name": "DMSP-OLS 2000/2005/2010", "category": "夜间灯光", "source_url": "https://eogdata.mines.edu/products/dmsp/", "license": "EOG/NOAA；DMSP V4 公有领域，请署名 EOG", "resolution": "约1km", "time_range": "2000/2005/2010", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/夜间灯光", "note": "已清洗并入图层"},
    {"id": 11, "name": "NPP-VIIRS 2015/2020", "category": "夜间灯光", "source_url": "https://eogdata.mines.edu/products/vnl/", "license": "EOG CC BY 4.0；引用 EOG", "resolution": "约500m", "time_range": "2015/2020", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/夜间灯光", "note": "已清洗并入图层；与 DMSP 不可直接比较；2025 年缺"},
    {"id": 12, "name": "OSM 重庆道路/POI/地名/水系", "category": "POI/路网", "source_url": "https://download.geofabrik.de/asia/china/chongqing/", "license": "ODbL 1.0；© OpenStreetMap contributors", "resolution": "矢量", "time_range": "2026-12-24 快照", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/OSM", "note": "现状路网/POI/标注；非历史逐年"},
    {"id": 13, "name": "重庆市 38 区县行政边界", "category": "行政边界", "source_url": "https://geo.datav.aliyun.com/areas_v3/bound/500000_full.json", "license": "DataV.GeoAtlas（上游高德），仅供学习交流", "resolution": "矢量", "time_range": "2026 现状", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/行政边界", "note": "2D 边界、3D 边界；正式出版需标准地图/审图"},
    {"id": 14, "name": "全国基础地理信息 1:25 万（GDB）", "category": "基础地理", "source_url": "https://www.webmap.cn/", "license": "下载协议：有限/不排他使用，不得对外分发", "resolution": "1:25万", "time_range": "现状版", "coordinate": "EPSG:4490", "downloaded": True, "local_path": "清洗后的数据/基础地理信息", "note": "归档/内部备用"},
]
(OUT / "data_sources.json").write_text(json.dumps(sources, ensure_ascii=False, indent=2), encoding="utf-8")

# 栅格资产快照
import rasterio
from rasterio.warp import transform_bounds

assets = []
for f in sorted(_DATA.rglob("*.tif")):
    try:
        with rasterio.open(f) as src:
            b = src.bounds
            assets.append({
                "id": len(assets) + 1,
                "name": f.stem,
                "category": f.parent.name,
                "epoch": next((int(y) for y in ["1980", "1990", "1995", "2000", "2005", "2010", "2015", "2020", "2025"] if y in f.name), None),
                "class_scheme": "六类" if ("CLCD" in f.name or "GlobeLand30" in f.name or "CNLUCC" in f.name) else "连续值",
                "file_path": str(f.relative_to(_DATA)),
                "bbox": [round(b.left, 4), round(b.bottom, 4), round(b.right, 4), round(b.top, 4)],
                "srid": int(src.crs.to_epsg() or 4490),
                "resolution": [round(abs(src.transform.a), 8), round(abs(src.transform.e), 8)],
                "nodata": src.nodata,
            })
    except Exception:
        pass
(OUT / "raster_assets.json").write_text(json.dumps(assets, ensure_ascii=False, indent=2), encoding="utf-8")
print("sources", len(sources), "assets", len(assets))
