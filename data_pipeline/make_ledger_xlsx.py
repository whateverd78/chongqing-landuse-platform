# -*- coding: utf-8 -*-
"""生成 06_数据总账.xlsx（与 06_数据总账.md 同一批台账）。"""
import sys
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

HEADERS = [
    "数据名称", "来源机构", "官方下载链接", "用途", "状态", "年份/时相",
    "缺口情况", "替代情况", "交叉验证指向", "本地存储地址", "处理脚本/版本",
    "许可/引用", "获取途径备注",
]

ROWS = [
    # 1.1 遥感影像与 DEM
    ["Landsat 5/7/8/9 Collection 2 Level-2 六期年度合成",
     "USGS/NASA（Microsoft Planetary Computer 托管）",
     "https://planetarycomputer.microsoft.com/dataset/landsat-c2-l2 ；备用 https://earthexplorer.usgs.gov/",
     "六期分类主数据（蓝/绿/红/近红/短波红1/短波红2）",
     "已到位已清洗", "2000/2005/2010/2015/2020/2025",
     "无（覆盖率 99.90–100%）", "Sentinel-2 L2A（仅 2015/2020/2025，非必要）",
     "与 CNLUCC、CLCD、GlobeLand30 三期对照做分类精度验证（见 06_数据总账.md 2.1）",
     "清洗后：清洗后的数据\\Landsat\\Landsat_{year}_重庆_30m.tif + _valid_count.tif；候选场景：原始数据\\影像\\Landsat候选场景.csv",
     "清洗脚本\\landsat_cog_mosaic.py、landsat_gapfill.py；下载脚本_Landsat_PlanetaryComputer.py",
     "USGS 公有领域（引用 USGS/NASA）",
     "Planetary Computer STAC 免账号，2026-12 实测下载成功"],
    ["Sentinel-2 L2A",
     "ESA（Copernicus）/ Microsoft Planetary Computer",
     "https://dataspace.copernicus.eu/ ；https://planetarycomputer.microsoft.com/dataset/sentinel-2-l2a",
     "分类补充", "非必要未下载", "2015/2020/2025",
     "2000–2010 无 S2（2015 年发射）；2015 重庆仅 8/9/12 月", "Landsat 六期（已清洗）",
     "不参与主分类", "无", "—", "ESA 开放许可", "非必要未下载（docs\\04）"],
    ["ASTER GDEM V3 30m",
     "NASA/METI（LP DAAC）",
     "https://lpdaac.usgs.gov/products/astgtmv003/ ；https://search.earthdata.nasa.gov/ （ASTGTM）",
     "高程/坡度/坡向地形因子", "已到位已清洗", "V3 版（2000 年代观测，2019 发布）",
     "无（30/30 幅齐全，CRC 通过）", "Copernicus DEM GLO-30（备选，已下载）",
     "高程 15–2802m，与 Copernicus DEM 交叉核对",
     "原始：原始数据\\DEM_GDEMV3_30m\\（30 zip）；清洗后：清洗后的数据\\DEM\\重庆市_DEM_30m.tif",
     "清洗脚本\\clean_all.py（拼接→双线性重投影→边界掩膜）",
     "NASA/METI 免费分发协议；标注“数据来源于地理空间数据云（gscloud.cn）”",
     "经 gscloud.cn 公开直链下载（原始发布方 LP DAAC）"],
    ["Copernicus DEM GLO-30（重庆）",
     "ESA / Copernicus",
     "https://dataspace.copernicus.eu/",
     "DEM 备选/交叉验证", "已到位未清洗", "GLO-30（2011–2015 观测）",
     "无", "ASTER GDEM（主用）", "与 ASTER GDEM 高程对比",
     "原始数据\\CopericusDEM-重庆市\\CopericusDEM-重庆市.tif（EPSG:4326，1″，int16，nodata -32767）",
     "未纳入清洗目录（待裁剪，可仿 clean_all.py）", "Copernicus 开放许可（标注 ©）",
     "已下载校验（504.1MB）"],
    ["重庆地形图（3D 模型，1 倍/25 倍起伏）",
     "世界地形图（GEBCO 2025 / GMT·Mapzen / AWS Terrain Tiles 底图生成）",
     "https://shijie.kk3k.com/?view=flat&lon=107.7388&lat=30.18805&x=107.7388&y=30.18805&zoom=37.98842&relief=25&lv=2&layers=continent%2Ccountry%2Cprovince&cover=1&solo=admin-cn-500000&orbit=1&bearing=0&tilt=32",
     "展示/三维可视化", "已到位（仅展示）", "当前（2026 生成）",
     "仅 3D 展示模型（stl/glb），非分析栅格；覆盖范围非完整重庆", "分析用 DEM 见 GDEM/Copernicus",
     "不参与空间分析",
     "原始数据\\重庆地形图\\{1倍地形起伏,25倍地形起伏}\\世界地形.{stl,glb} + 世界地形参数.json",
     "无（直接使用）", "GEBCO 2025（注明底图来源）", "网页工具导出，仅展示用途"],
    # 1.2 土地覆盖
    ["GlobeLand30 全球地表覆盖（重庆 3 期）",
     "自然资源部/国家基础地理信息中心（NGCC）",
     "http://www.globallandcover.com/ （注册申请）",
     "分类精度验证参考", "已到位已清洗", "2000/2010/2020（30m）",
     "无（2025 无此产品版次）", "CLCD 六期（含 2025）",
     "Landsat 六期分类 ↔ GlobeLand30 三期逐像元对照（10 类原码保留）",
     "原始：原始数据\\重庆地表覆盖\\{2000年,2010年,2020年}\\；清洗后：清洗后的数据\\地表覆盖\\GlobeLand30_{2000,2010,2020}_重庆_30m.tif",
     "清洗脚本\\clean_all.py（逐幅最近邻重投影→合并→掩膜）",
     "GlobeLand30 使用协议（免费注册申请；成果标注）",
     "官方平台注册下载；2020 期经 MD5 复核重下"],
    ["CLCD 中国逐年土地覆盖（重庆 6 期）",
     "武汉大学（Yang Jie & Huang Xin）",
     "官方 DOI：https://doi.org/10.5281/zenodo.18180184 （记录页 https://zenodo.org/records/18180184 ）",
     "参考/交叉验证；CNLUCC 2025 替代参考", "已到位已清洗",
     "2000/2005/2010/2015/2020/2025（30m，9 类）", "无",
     "本行即替代数据（替代 CNLUCC 2025）",
     "Landsat 六期分类 ↔ CLCD 六期；CNLUCC(6类) ↔ CLCD(9类) 对照见 md 2.2",
     "原始：原始数据\\CLCD\\CLCD_v01_{year}_albert_province.zip（CRC 通过）；清洗后：清洗后的数据\\CLCD\\CLCD_{year}_重庆_30m.tif",
     "清洗脚本\\process_clcd.py（2026-12-26，解压→最近邻重投影 EPSG:4490→边界掩膜）",
     "CC BY 4.0；引用 Yang J., Huang X.（ESSD）；DOI 10.5281/zenodo.18180184",
     "经第三方网盘转存获取（CSDN 分享，非官方链接）；官方 Zenodo 当前网络 DNS 不可解析；正式引用用官方 DOI"],
    ["CNLUCC 中国多时期土地利用遥感监测数据（1km）",
     "中科院资源环境科学数据中心（RESDC，徐新良）；1980–2015 副本来自 TPDC",
     "https://www.resdc.cn/DOI/DOI.aspx?DOIID=201 ；TPDC：https://data.tpdc.ac.cn/en/data/a75843b4-6591-4a69-a5e4-6f94099ddc2d ；AtomGit 镜像：https://atomgit.com/open-source-toolkit/0b97a",
     "参考/交叉验证", "1980–2015+2020 已归档；2025 缺口/待补",
     "1980/1990/1995/2000/2005/2010/2015（1km，7 期）；2020（1km，RESDC 登录下载）",
     "2025 官方 1km 仅 VIP/付费，无免费入口（预计 3 天内经 RESDC 渠道拿到后补登记）",
     "2025 用 CLCD 2025（已下载清洗）替代；不得将 CLCD 写成 CNLUCC",
     "Landsat 六期分类 ↔ CNLUCC 2000–2020；CNLUCC(6类)↔CLCD(9类) 对照见 md 2.2",
     "原始：原始数据\\CNLUCC\\{TPDC_CNLUCC_1km_1980-2015.rar, AtomGit镜像_CNLUCC_1km_1980-2015.zip, 2020年.rar}；2020 已解压校验：原始数据\\CNLUCC\\_extracted\\2020年\\ld2020（Albers Krasovsky，1km，uint8，11–99 二级类，255=nodata，4045×4845）",
     "未转 GeoTIFF（待清洗步骤见归档\\归档清单.md；可仿 process_gdp.py）",
     "CNLUCC DOI：10.12078/2026071401（旧 10.12078/2018070201）",
     "1980–2015：TPDC 官方 FTP + AtomGit 镜像；2020：用户 RESDC 登录下载；2025 待补"],
    ["中国 30m 土地利用（1990–2020）/ 中国 1km 国土空间格局（2000/2010/2020）",
     "国家地球系统科学数据中心（geodata.cn）",
     "30m：https://www.geodata.cn/main/face_science_detail?guid=20269555086380&publisherGuid=716744287495931 ；1km：https://www.geodata.cn/main/face_science_detail?guid=22532207895048&publisherGuid=716744287495931",
     "CNLUCC 备选（30m）", "非必要未下载", "1990–2020 / 2000·2010·2020",
     "需订单审核，未申请", "CLCD/CNLUCC 已够用", "—", "无", "—", "geodata 平台标注",
     "未下载（非必要）"],
    # 1.3 社会经济与人口
    ["中国GDP空间分布公里网格数据集（1km，实测）",
     "中科院资源环境科学数据中心（RESDC，徐新良）",
     "https://www.resdc.cn/DOI/DOI.aspx?DOIid=33 ；geodata 镜像：1995–2019 https://www.geodata.cn/main/face_science_detail?guid=41806642099779&publisherGuid=716744287495931 ；2019/2020 https://www.geodata.cn/main/face_science_detail?guid=214990761183018&publisherGuid=236695696602132",
     "GDP 密度因子（2000–2020 实测）", "已到位已清洗",
     "2000/2005/2010/2015/2020（1km，万元/km² 当年价）",
     "无（2025 无实测，见 SSP2 行）", "2025 用 SSP2 投影仅备查",
     "与重庆市统计年鉴区县 GDP 汇总核对；与 SSP2 2020 投影比较时注意价格基准",
     "原始：原始数据\\中国GDP空间分布公里网格数据集\\数据GDP{year}年.rar（ArcInfo GRID，Albers Krasovsky，float32）；清洗后：清洗后的数据\\GDP\\GDP_{year}_重庆_1km.tif",
     "清洗脚本\\process_gdp.py（2026-12-26，7z 解压→AIG 读取→最近邻重投影 EPSG:4490 0.0083333°→边界掩膜）",
     "RESDC 数据注册与出版系统；引用徐新良 DOI:10.12078/2017121102",
     "经官方订单渠道获取（RESDC/geodata）；未记网盘"],
    ["ScienceDB SSP 人口经济格点 v2——中国 GDP 2025（SSP2 投影）",
     "姜彤、苏布达等（Science Data Bank / ScienceDB）",
     "https://doi.org/10.57760/sciencedb.01683 （数据页 https://www.scidb.cn/detail?dataSetId=01683 ）",
     "2025 GDP 密度（仅备查；按“2025 不展示”口径暂不用于等权时序）", "已到位（仅备查）",
     "2020–2100 每 5 年（本项取 2025 列）", "2025 无公开实测 GDP 网格",
     "无实测替代；可用 RESDC 2024 或 SSP2 投影（需注明）",
     "2025 GDP 为 SSP2 情景投影（仅备查），与 RESDC 2000–2020 实测严格区分（md 2.3）",
     "原始：原始数据\\GDP\\SSPs_GDP_CHINA_v2_SSP2.mat（1.66GB，SHA256 00889CFD4D25C468EF4BCA2E3260AFD57B0AD629538D82C78099BB6A0FEA892E）；提取后：清洗后的数据\\GDP\\GDP_2025_SSP2_China_1km_2020price.tif（EPSG:4326，1km，万元/km² 2020 年价）",
     "一次性提取（脚本未保留；方法见 清洗后的数据\\GDP\\README.md）",
     "CC BY 4.0；引用姜彤等 DOI 10.57760/sciencedb.01683",
     "ScienceDB 官方直链（重庆直连，8 线程分段下载，2026-12-25）"],
    ["长江经济带 100m 人口密度（2000–2020）",
     "国家地球系统科学数据中心（geodata.cn）",
     "https://www.geodata.cn/main/face_science_detail?guid=179778756881034 （DOI 10.12041/geodata.179778756881034.ver1.db）",
     "人口密度因子", "已到位已清洗", "2000/2005/2010/2015/2020（100m）",
     "2025 不在该数据集范围（无公开 2025）", "无免费 2025 替代（如实登记缺口）",
     "WorldPop 提取，可与统计年鉴常住人口核对",
     "原始：原始数据\\长江经济带 100m 人口密度\\{year}\\*.part*.rar（2000/2005/2010/2015 两卷、2020 三卷）；清洗后：清洗后的数据\\人口密度\\人口密度_{year}_重庆_100m.tif",
     "清洗脚本\\process_pop.py（2026-12-26，7z 合并解压→窗口读取→双线性重投影 EPSG:4490 0.0008333°→边界掩膜）",
     "geodata 平台标注；引用数据集 DOI", "geodata 数据订单获取；未记网盘"],
    ["重庆市统计年鉴/区县社会经济统计",
     "重庆市统计局",
     "https://tjj.cq.gov.cn/",
     "区县 GDP、常住人口等统计核对", "未下载/未整理", "2000–2025 逐年",
     "尚未整理入仓", "用 GDP/人口网格数据", "与 GDP/人口网格总量核对",
     "未入仓（原始数据\\社会经济\\ 未建）", "—", "政府统计数据（注明来源年鉴）", "待办"],
    ["2025 年人口密度 / 夜间灯光",
     "—",
     "无公开 2025 官方免费来源（灯光见 https://eogdata.mines.edu/products/vnl/ ）",
     "第六时相因子", "缺口", "2025",
     "无公开 2025：人口密度数据集止于 2020；EOG 未见 2025 年度合成",
     "人口无免费替代；灯光可自行做月合成（未做）", "—", "无", "—", "—",
     "如实登记缺口，不编造"],
    # 1.4 夜间灯光
    ["DMSP-OLS 夜间灯光（v.4 年度）",
     "NOAA / Colorado School of Mines EOG",
     "https://eogdata.mines.edu/products/dmsp/",
     "夜间灯光因子（2000/2005/2010）", "已到位未清洗（已校验）", "2000/2005/2010",
     "2025 无 DMSP（卫星退役，见 2025 缺口行）", "2015/2020 用 NPP-VIIRS",
     "与 NPP 衔接注意两代传感器差异（DMSP 0–63 uint8；NPP 连续值）",
     "原始数据\\中国夜间灯光\\DMSP{2000,2005,2010}.rar（ArcInfo GRID，EPSG:4326，0.0083333°≈1km，uint8 0–63，255=nodata，73.43–135.09°E/18.16–53.56°N）；DMSP2000 已解压校验：原始数据\\中国夜间灯光\\_extracted\\DMSP2000\\dmsp2000",
     "待裁剪（可仿 process_pop.py 窗口化；解压用 NVIDIA App 7z.exe）",
     "NOAA/EOG 公开；引用 EOG 与 DMSP-OLS 来源",
     "经国内公开分享转存获取（未记网盘链接），官方链接为 EOG"],
    ["NPP-VIIRS 夜间灯光（年度）",
     "NOAA / Colorado School of Mines EOG",
     "https://eogdata.mines.edu/products/vnl/",
     "夜间灯光因子（2015/2020）", "已到位未清洗（已校验）", "2015/2020",
     "2025 缺（见 2025 缺口行）", "—",
     "与 DMSP 跨传感器一致性处理（抽样少量负值建议按 0/掩膜处理）",
     "原始数据\\中国夜间灯光\\NPP{2015,2020}.rar（ArcInfo GRID，EPSG:4326，0.0041667°≈500m，float32，nodata -3.4028e38，73.44–135.09°E/6.32–53.56°N）",
     "待裁剪（同上）", "NOAA/EOG 公开；引用 EOG 与 VIIRS 来源",
     "同上（官方链接为 EOG）"],
    # 1.5 矢量/基础地理
    ["基础地理信息 GDB 1:250 万（H48/H49/I49）",
     "自然资源部（全国地理信息资源目录服务系统 公众版）",
     "全国地理信息资源目录服务系统（公众版）：https://www.webmap.cn/main.do?method=index3 ；天地图成果目录：https://mulu.tianditu.gov.cn/",
     "水系/交通/居民地/境界/地貌/地名；2000–2020 历史路网近似（非高精度）",
     "已到位已清洗", "1:250 万现状版（无逐年历史）",
     "无逐年历史版", "OSM 现状路网（2025 时相）；历史时段用 GDB 近似并说明",
     "道路/水系与 OSM 现状对比（时间口径注明）",
     "原始：原始数据\\重庆地区块公共版基础地理信息数据.zip；清洗后：清洗后的数据\\基础地理信息\\重庆市基础地理信息_裁剪.gpkg（23 图层，17,768 要素，EPSG:4490）",
     "清洗脚本\\clean_all.py（解压→跨图幅合并→边界裁剪→退化几何过滤）",
     "全国地理信息资源目录服务系统公众版许可；注明“天地图”", "官方公开下载"],
    ["重庆市行政边界（市级）",
     "公开可视化版（DataV GeoAtlas / 地方可视化源）；官方权威版见天地图行",
     "https://geo.datav.aliyun.com/areas_v3/bound/500000_full.json （官方标准地图另有入口，按审图要求）",
     "市级裁切/掩膜", "已到位已清洗", "现状（2026 口径）",
     "可视化级精度，非官方测绘成果", "天地图测绘成果（需申请）",
     "市级与 38 区县面积互核（≈84,048 / 84,063 km²）",
     "原始：原始数据\\重庆市行政区划可视化\\重庆市行政区划可视化.geojson；清洗后：清洗后的数据\\行政边界\\重庆市行政边界.{geojson,gpkg}",
     "清洗脚本\\clean_all.py", "公开数据（标注来源；正式制图需标准地图审图）", "公开下载（DataV）"],
    ["重庆市 38 区县边界",
     "阿里云 DataV GeoAtlas（公开）",
     "https://geo.datav.aliyun.com/areas_v3/bound/500000_full.json",
     "区县尺度统计/热点", "已到位已清洗", "现状",
     "可视化级精度；官方权威版需天地图申请",
     "天地图测绘成果（需申请）",
     "38 要素与任务书口径一致；重庆市_县.geojson 为 2026 两江新区口径 37 要素仅参考",
     "原始：原始数据\\重庆市行政区划可视化\\重庆市_38区县.geojson；清洗后：清洗后的数据\\行政边界\\重庆市_38区县.gpkg（38 要素，EPSG:4490，已修复 6 个无效几何）",
     "清洗脚本\\process_38county_boundary.py", "公开数据（标注 DataV GeoAtlas 来源）", "公开下载"],
    ["天地图测绘成果（1:1万/1:5万地形图、DOM、DEM、行政区划）",
     "自然资源部/国家基础地理信息中心（天地图）",
     "https://cloudcenter.tianditu.gov.cn/dataSource ；平台入口 https://lbs.tianditu.gov.cn/",
     "官方权威底图/边界（如需）", "非必要/未下载", "—",
     "1:1万/1:5万按图幅，部分涉密/需申请",
     "底图用天地图在线 WMTS 或已有 GDB；边界用 DataV 公开版",
     "—", "无", "—", "天地图用户协议",
     "分析已有 DEM/GDB/Landsat，无需另下"],
    ["OSM 重庆提取（道路/POI/地名/水系）",
     "OpenStreetMap 贡献者（Geofabrik 分发）",
     "https://download.geofabrik.de/asia/china/chongqing/ （2026-12-24 快照）",
     "距道路因子 + POI 密度（2025 现状时相）", "已到位已清洗",
     "2026-12-24 当前快照（非历史逐年）",
     "历史 2000–2020 高精度路网/POI 无免费源（BNU FTP 3 次失败已放弃）",
     "历史时段用 GDB 1:250 万近似并注明时间不一致；2000/2005/2010 建议不用 POI 因子",
     "OSM 现状路网 ↔ GDB 1:250 万道路核对",
     "原始：原始数据\\OSM\\{chongqing-latest.osm.pbf, chongqing.gpkg, chongqing-latest-free.gpkg.zip}；清洗后：清洗后的数据\\OSM\\OSM_重庆_{道路,POI,地名,水系}.gpkg（EPSG:4490，裁剪后 157,191 / 7,757 / 3,670 / 4,107 要素）",
     "清洗脚本\\process_osm.py（2026-12-26，重投影→边界裁剪→退化几何过滤）",
     "ODbL 1.0；注明 “© OpenStreetMap contributors”",
     "Geofabrik 官方（经德国节点下载，2026-12-24 实测）"],
    ["BNU 历史 OSM POI（2014–2025）",
     "北京师范大学",
     "https://sssdata.bnu.edu.cn/tabid/36/ArticleID/150/frtid/20/Default.aspx （FTP 210.31.77.10）",
     "历史 POI（备用）", "已放弃", "2014–2025 逐年",
     "FTP 端口 21 三次连接超时（网络拦截）",
     "OSM gis_osm_pois_free 现状 POI；2014 年前无免费逐年 POI", "—", "无", "—",
     "页面标注“院内外公开使用”", "已放弃（3 次失败，记录于 docs\\05）"],
    ["Overture Maps（Places/Transportation，备选）",
     "Overture Maps Foundation",
     "https://docs.overturemaps.org/",
     "POI/路网备选", "非必要未下载", "当前", "未测/未下载", "OSM 已够用",
     "—", "无", "—", "CDLA-Permissive-2.0", "非必要未下载"],
]

wb = Workbook()
ws = wb.active
ws.title = "数据总账"

thin = Side(style="thin", color="999999")
border = Border(left=thin, right=thin, top=thin, bottom=thin)
head_fill = PatternFill("solid", fgColor="1F4E79")
head_font = Font(bold=True, color="FFFFFF", size=11)
cell_font = Font(size=10)
wrap = Alignment(wrap_text=True, vertical="top")

for c, h in enumerate(HEADERS, 1):
    cell = ws.cell(row=1, column=c, value=h)
    cell.fill = head_fill
    cell.font = head_font
    cell.alignment = Alignment(wrap_text=True, vertical="center", horizontal="center")
    cell.border = border

for r, row in enumerate(ROWS, 2):
    for c, v in enumerate(row, 1):
        cell = ws.cell(row=r, column=c, value=v)
        cell.font = cell_font
        cell.alignment = wrap
        cell.border = border

widths = [26, 22, 40, 22, 16, 20, 28, 26, 30, 40, 30, 26, 28]
for i, w in enumerate(widths, 1):
    ws.column_dimensions[chr(64 + i)].width = w
ws.freeze_panes = "B2"
ws.auto_filter.ref = f"A1:M{len(ROWS) + 1}"

# 说明 sheet
ws2 = wb.create_sheet("说明")
notes = [
    ["06_数据总账.xlsx —— 编制说明（2026-12-26）"],
    [""],
    ["1. 全部条目来自真实下载/检索记录；官方下载链接只写官网、DOI、官方数据平台，不写网盘。"],
    ["2. 历史上经网盘/第三方转存取得的，只在“获取途径备注”注明“经第三方转存获取，非官方链接”。"],
    ["3. 状态列：已到位已清洗 / 已到位未清洗 / 非必要未下载 / 缺口（待补）。"],
    ["4. 交叉验证要点：Landsat 六期分类 ↔ CNLUCC / CLCD / GlobeLand30；CNLUCC(6类)与CLCD(9类)对应关系见 06_数据总账.md 2.2。"],
    ["5. 2025 GDP 为 ScienceDB SSP2 情景投影（仅备查），与 RESDC 2000–2020 实测严格区分（md 2.3）。"],
    ["6. CNLUCC 2025 尚未获取（预计 3 天内拿到）：状态“缺口/待补”，替代“CLCD 2025（已下载）”。"],
    ["7. 重庆地形图（3D 模型）仅 3D 展示、非分析栅格。"],
    ["8. 天地图测绘成果：非必要/未下载；底图可用天地图在线 WMTS 或已有 GDB。"],
    ["9. OSM 为 2026-12-24 快照；历史 2000–2020 只有 GDB 1:250 万，不是历史高精度。"],
    ["10. 2025 年人口密度与夜间灯光为缺口（无公开 2025），如实登记。"],
    ["11. 链接核实记录：见 06_数据总账.md 第三节（本机直连探测 + 检索；LP DAAC 503 反爬、EOG SSL 证书、Zenodo DNS 不可解析、Geofabrik 需德国节点，均为环境问题而非链接失效）。"],
    ["12. 归档映射（原始→清洗→总账、校验值、待办）：代码\\数据集\\归档\\归档清单.md。"],
]
for r, row in enumerate(notes, 1):
    for c, v in enumerate(row, 1):
        cell = ws2.cell(row=r, column=c, value=v)
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        if r == 1:
            cell.font = Font(bold=True, size=12)
ws2.column_dimensions["A"].width = 130

out = "code/docs/06_数据总账.xlsx"
wb.save(out)
print("XLSX_SAVED:", out, "| rows:", len(ROWS))
