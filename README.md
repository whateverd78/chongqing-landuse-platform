# 基于多源时空大数据的重庆市土地利用变化特征挖掘可视化平台


## 当前版次说明（2026-12-29，重要）

> **2030 三情景当前为“非正式/演示/参考版”，不是精度达标的正式版。**

- T2b 人工样本（1800 条）已完成，但最终类别失衡：草地 train 1 / val 0、未利用地 train 8 / val 4；用户选择方案 C 接受；
- T3 六期分类 OA 0.7130–0.7833、Kappa 0.5747–0.6798，**六期均未达到任务书 OA≥0.85、Kappa≥0.80**；
- T4 PLUS LEAS 训练抽样 250,000 个变化像元（非正式版内存约束）；三情景 2030 建设用地新增 natural 1,168,450 / farmland 934,750 / ecological 817,900 像元；
- T4f 回测 Kappa 0.6452，**未达到 0.75**；
- 一张图与多情景页面已接入真实 T4 结果，并在页面与图例中标注“非正式/演示/参考”；
- 正式版验收不通过；详见 [27_2030非正式版验收报告.md](<代码/主程序/docs/27_2030非正式版验收报告.md>) 与 [26_低精度与非正式版决策.md](<代码/主程序/docs/26_低精度与非正式版决策.md>)；
- T8 目录整理按原计划仅在最终验收后启动，当前未执行。

## 一、项目定位

以重庆市（8.24 万 km²，38 区县）为研究区，按「数据融合 → 特征挖掘 → 平台实现 → 应用验证」主线，
定量刻画 2000—2025 年土地利用的数量结构、转移关系、时空格局与驱动机制，并以 WebGIS 平台提供
「一张图浏览 / 变化监测与特征分析 / 专题统计与图表 / 多情景模拟可视化 / 后台数据管理」五大功能模块。

## 二、技术栈（已锁定口径）

| 层次 | 选型 | 说明 |
|---|---|---|
| 前端 | Vue 3 + Vite + Pinia + **OpenLayers** | 无 API Key、原生对接 GeoServer WMS/WMTS，适配 CGCS2000；Mapbox 为可选替代 |
| 后端 | Python **Flask** + Flask-SQLAlchemy + Flask-CORS | 学生有 Vue + Flask 课程经验，比 Django 更快落地 |
| 空间库 | **PostgreSQL + PostGIS** | 矢量与区县统计、元数据 |
| 地图服务 | **GeoServer** | 发布六期土地利用栅格瓦片（WMS/WMTS） |
| 分析 | Python：rasterio / geopandas / scikit-learn / numpy | 随机森林分类、转移矩阵、动态度、景观指数、冷热点、地理探测器、PLUS |
| 部署 | docker-compose | PostGIS + GeoServer 一键起 |

## 三、数据口径（务必一致）

- **坐标系**：CGCS2000（EPSG:4490），栅格统一重采样至 **30 m**。
- **地类体系**（六类，编码与渲染色固定）：

| 编码 | 地类 | 颜色 |
|---|---|---|
| 10 | 耕地 | #FDE9A9 |
| 20 | 林地 | #1A9850 |
| 30 | 草地 | #A6D96A |
| 40 | 水域 | #2166AC |
| 50 | 建设用地 | #D73027 |
| 60 | 未利用地 | #BDBDBD |

- **时相**：2000 / 2005 / 2010 / 2015 / 2020 / 2025（六期）。
- **地理探测器七因子**：高程、坡度、距河流距离、距道路距离、人口密度、GDP 密度、夜间灯光强度。
- **PLUS 情景**：自然发展 / 耕地保护 / 生态优先（2025 基期 → 预测 2030）。
- **典型区**：渝北区、九龙坡区、万州区。

## 四、目录结构

```
主程序/
├─ README.md                 本说明
├─ docker-compose.yml        PostGIS + GeoServer 一键启动
├─ .env.example              环境变量样例
├─ db/
│  └─ init.sql               PostGIS 建库/建表脚本
├─ backend/                  Flask 后端（REST API）
├─ frontend/                 Vue3 + OpenLayers 前端
├─ analysis/                 Python 分析管线
└─ docs/
   ├─ 01_数据下载指南.md     登录数据下载步骤 + 数据缺口登记
   ├─ 02_部署文档.md         部署与使用说明
   ├─ 03_数据字典.md         数据库与文件口径
   ├─ 06_数据总账.md         数据来源、许可、数据量总账
   └─ 15_数据来源使用声明与引用规范.md  数据使用声明、原文、引用格式
```

## 五、快速开始

Windows 下可直接双击 `启动项目.bat`：自动检查 `.venv`、Node 依赖，启动后端（5000）和前端（5173），健康检查通过后打开 `http://127.0.0.1:5173/map`。后端/前端各占一个控制台窗口，关闭对应窗口即停止。需要一键结束时双击 `停止项目.bat`（按窗口标题和 5000/5173 端口关闭本项目进程，不影响其它程序）。

```bash
# 1) 起空间依赖
docker compose up -d

# 2) 后端
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install -r requirements.txt
python run.py            # http://127.0.0.1:5000/api

# 3) 前端
cd frontend
npm install
npm run dev              # http://localhost:5173

# 4) 分析（在真实数据到位后按序执行）
cd analysis
python 01_preprocess/mosaic_dem.py
```

> 无 Docker（无 PostGIS/GeoServer）也可运行：后端自动回退到本地真实数据（六期 Landsat 概览 + CLCD 六期参考统计 + 38 区县边界），详见 `docs/02_部署文档.md` 与 `docs/07_运行与修复记录.md`。数据总账见 `docs/06_数据总账.md`。

## 六、数据现状与缺口（2026-12-26 更新）

- **已到位并清洗**：Landsat 六期 30m、ASTER DEM、CLCD 六期、GlobeLand30 三期、CNLUCC 1980–2020 八期、人口 2000–2020（geodata）+ 2025（WorldPop）、GDP 2000–2020 + 2025 SSP2 投影、DMSP/NPP 夜间灯光 2000–2020、OSM、GDB、38 区县边界。
- **本次新增图层**：CNLUCC 参考（2000–2020，1km 六类）、夜间灯光（2000–2020，1km）、人口 2025（WorldPop，100m）；总目录 **11 组 / 48 项**（OSM 道路/POI/地名/水系合并为一组，用按钮切换专题）。
- **仍缺**：2025 夜间灯光（EOG 需免费账号）、CNLUCC 2025（官方 VIP，用 CLCD 2025 替代）、2025 实测 GDP、2000–2020 历史高精度 POI/路网、人工标注样本、Landsat 六期分类与分析结果（变化监测/统计/模拟接口仍空）。
- **后台数据管理**：无数据库时回退本地快照（数据源 14、栅格资产 101、参考样本 1800；样本非人工标注）。
- 平台**不含任何编造的地类/统计数值**：分析脚本在真实数据/样本到位前会明确报错并提示数据路径。
  缺口、检索与补全记录详见 `docs/01_数据下载指南.md` 与 `docs/16_模块数据缺口与补全记录.md`。

## 七、数据来源、使用声明与引用（2026-12-26）

- 完整声明、使用条款与引用格式见 [docs/15_数据来源使用声明与引用规范.md](<docs/15_数据来源使用声明与引用规范.md>)；平台页面见 `/static/docs/data-sources.html`，3D 数据页见 `/static/docs/terrain3d.html`。
- 项目仅用于**非商业科学研究与教学**；不对外分发原始数据；论文/报告/平台页面须标注数据来源并按各平台要求引用；可公开成果按国家地球系统科学数据中心要求提交。
- 主要数据引用：
  - Landsat 4-5 TM Level-2（DOI:10.5066/P9IAXOVV）、Landsat 7 ETM+ Level-2（10.5066/P9C7I13B）、Landsat 8-9 OLI/TIRS Level-2（10.5066/P9OGBGM6），USGS/NASA 公有领域，建议引用；
  - ASTER GDEM V3：NASA/METI/AIST 等，DOI:10.5067/ASTER/ASTGTM.003；
  - CLCD：Yang & Huang (2021, ESSD, DOI:10.5194/essd-13-3907-2021) 与数据集 DOI:10.5281/zenodo.18180184，CC BY 4.0；
  - GlobeLand30：Chen et al. (2015, ISPRS J. Photogramm. Remote Sens., DOI:10.1016/j.isprsjprs.2014.09.002)，注册下载、未经授权不得商业使用；
  - 长江经济带 100m 人口密度：国家地球系统科学数据中心，DOI:10.12041/geodata.179778756881034.ver1.db，CSTR:17099.11.G179778756881034.20220715.v1；使用声明按 geodata.cn 原文执行；
  - WorldPop 2025：Bondarenko et al. 2025，DOI:10.5258/SOTON/WP00839，CC BY 4.0（估算/alpha，非普查）；
  - GDP 实测：徐新良，中国GDP空间分布公里网格数据集，RESDC，2017，DOI:10.12078/2017121102；
  - GDP 2025 SSP2 投影：姜彤、苏布达等，共享社会经济路径(SSP1-5)全球及中国人口经济格点数据集_v2，Science Data Bank，DOI:10.57760/sciencedb.01683，CC BY 4.0（仅备查、非实测）；
  - OSM：© OpenStreetMap contributors，ODbL 1.0（Geofabrik 重庆提取，2026-12-24 快照）；
  - 行政边界：阿里云 DataV.GeoAtlas（上游高德开放平台，仅供学习交流；正式出版需标准地图/审图）；
  - CNLUCC：徐新良，RESDC，2026，DOI:10.12078/2026071401（1980–2020 已清洗，2000–2020 入图层；2025 缺口不编造）；
  - DMSP-OLS / NPP-VIIRS 夜间灯光：NOAA/EOG，CC BY 4.0（DMSP V4 公有领域）；2000–2020 已入图层，2025 缺。
- 国家地球系统科学数据中心数据的致谢：“国家地球系统科学数据中心(https://www.geodata.cn)提供数据支撑。”；英文：Acknowledgement for the data support from "National Earth System Science Data Center. (https://www.geodata.cn)".
- 平台内每个图层的“查看数据记录页”指向对应官方记录页；右侧新增“数据来源与使用声明”入口。

