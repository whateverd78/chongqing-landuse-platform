# 05 POI / 高精度路网 / GDP 密度因子——免费来源检索

2026-12-25 检索；部分链接已实际连通测试（测试环境：重庆联通直连，部分走本地代理）。

## 一、POI（兴趣点）

| 来源 | 覆盖/年份 | 格式 | 获取 | 实测 |
|---|---|---|---|---|
| **北师大 OSM POI（2014–2025）** https://sssdata.bnu.edu.cn/tabid/36/ArticleID/150/frtid/20/Default.aspx | 2014–2025，全国；每年 1 个 Shp | Shp，WGS84；字段 `fclass`、`name` | 页面给出 FTP：`210.31.77.10`，账号 `POIs`，密码 `Sss+`；页面标注“院内外公开使用” | 本次 FTP 连接超时（端口 21 可能被网络拦截）；建议用 FileZilla/浏览器 FTP 重试 |
| **OSM 中国 PBF**（Geofabrik） | 当前；POI 可从 PBF 中过滤 | PBF | 见下“路网”；用 osmium 过滤 amenity/shop/tourism 等 | 见下 |
| **OSM 中国 PBF**（OSM France） | 当前 | PBF | 见下“路网” | 直连可访问，速度慢 |
| Overture Maps Places（备选） | 当前；全球 | GeoParquet | https://docs.overturemaps.org/ ；CDLA-Permissive-2.0 | 未测 |

**注意**：BNU/OSM 的 POI 精度和完整性低于高德/百度，某些地区有缺失；页面本身也提示。**2014 年以前没有该免费逐年 POI**；2000/2005/2010 可考虑使用 GDB 的现状/历史要素或说明使用“现状 POI 静态底图”，不要伪造历史 POI。

## 二、高精度路网

| 来源 | 数据量 | 许可 | 链接 | 实测 |
|---|---|---|---|---|
| **Geofabrik China OSM PBF** | 约 **1.67 GB** | OpenStreetMap ODbL | https://download.geofabrik.de/asia/china-latest.osm.pbf | 本机直连超时；经本地代理 7897 测试 1MB 约 **0.21 MB/s** |
| **OSM France China PBF** | 约 **1.83 GB** | ODbL | https://download.openstreetmap.fr/extracts/asia/china-latest.osm.pbf | 本机直连可访问，约 **0.04 MB/s**（很慢） |
| 现有 GDB 1:250 万道路 | 已有 | 项目数据 | `GDB 基础地理信息_裁剪.gpkg` | 可用于 2000–2020 历史近似；不是高精度 |
| Overture Transportation（备选） | 当前 | CDLA-Permissive-2.0 | https://docs.overturemaps.org/ | 未测 |

使用方法：用 `osmium tags-filter` / `ogr2ogr` 从 PBF 过滤 `highway=*`，裁剪重庆并转 EPSG:4490；OSM 路网更新到当前，**不是 2000–2020 逐年历史路网**。早期时段只能用 GDB 1:250万道路或说明使用“现状路网”作为近似。

## 三、GDP 密度因子

| 来源 | 年份/分辨率 | 获取条件 | 备注 |
|---|---|---|---|
| **geodata 中国GDP空间分布公里网格数据集（1995–2019）** | 1995–2019，1km | 完全共享；加入数据订单 → 人工审核 | https://www.geodata.cn/main/face_science_detail?guid=41806642099779&publisherGuid=716744287495931 |
| **geodata 中国公里网格GDP数据集（2019、2020）** | 2019、2020，1km | 加入订单/审核 | https://www.geodata.cn/main/face_science_detail?guid=214990761183018&publisherGuid=236695696602132 |
| **RESDC 中国GDP空间分布公里网格数据集** | 1995、2000、2005、2010、2015、2020–2024，1km | 官网全量**不免费**；会员登录可下样例，全量需联系/购买 | https://www.resdc.cn/DOI/DOI.aspx?DOIid=33 |
| **ScienceDB SSP 人口经济格点数据集 v2** | 2020–2100，1km，SSP1–5；含 2025 投影 | 免费，CC BY 4.0；DOI 10.57760/sciencedb.01683 | https://doi.org/10.57760/sciencedb.01683 ；**是情景投影，不是实测** |
| **Zenodo 中国 GDP 与三产 2000–2100** | 历史 2000–2023，500m；未来 2025–2100，五 SSP | 免费；总量约 15.6 GB；Zenodo 在重庆直连被 DNS/网络限制 | https://zenodo.org/records/21901721 |

**2025 年说明**：没有公开的 2025 年实测 1km GDP 网格。可用：
1. **RESDC 2024 年 1km GDP**（最新实测，但官方全量不免费，需权限）；
2. **SSP2-2025 投影**（ScienceDB，免费；论文注明情景投影，不是实测）；
3. 用 2024 年实测值作为 2025 年代理（需在方法中说明）。
**不要直接把 2025 说成“实测 GDP”**。

## 四、建议组合
- **POI**：2015/2020/2025 用 BNU OSM 2014–2025（若 FTP 可用）或 OSM PBF 过滤；2000/2005/2010 无免费逐年 POI，需说明或不用该因子。
- **高精度路网**：2025 用 Geofabrik/OSM France 当前 OSM；2000–2020 用 GDB 1:250万道路，论文中说明时间不一致。
- **GDP**：2000/2005/2010/2015 用 geodata 1995–2019；2020 用 geodata 2019/2020；2025 用 SSP2 投影或 RESDC 2024 代理；全部注明来源与时间口径。
- 以上均为外部数据；正式论文引用按各平台要求标注（OSM/ODbL、BNU、geodata、ScienceDB/RESDC、Zenodo）。

## 五、现在哪些数据值得靠切换 IP 下载（2026-12-25 补充）

| 数据 | 换 IP 能否解决 | 用哪个节点 | 说明 |
|---|---|---|---|
| **Geofabrik 中国 OSM PBF**（路网+POI） | 能 | **德国/欧洲**（Geofabrik 在德国）；美东次之 | 本机直连超时，走代理可用（实测约 0.21 MB/s）；1.67 GB |
| **OSM France 中国 PBF** | 能（或直连） | 欧洲（法国） | 直连可访问但仅约 0.04 MB/s；1.83 GB |
| **Overture Places / Transportation** | 能 | **美国西海岸**（AWS us-west-2） | 用 `overturemaps download --bbox=105.287,28.164,110.190,32.212 --type=place -f geojson -o chongqing_places.geojson`；只取重庆 bbox，不要下全球 |
| **BNU OSM POI FTP** | 不建议靠换 IP | 中国直连 | 端口 21 连接超时；HTTP 代理不能转 FTP；改用 OSM PBF 提取 POI 即可 |
| **ScienceDB SSP v2** | 不需要 | 重庆/中国直连 | 国内可访问；按需选 China GDP 1km；2025 是投影不是实测 |
| **RESDC GDP** | 不需要 | 中国直连 | 2000–2020 已下载；2025 无公开实测 |
| 2025 实测 GDP、2000–2010 POI、2000–2020 高精度历史路网 | **不能** | — | 没有免费来源，换 IP 也拿不到；只能说明缺口或用替代品 |

### 建议
- **只需要一个能同时解决 POI+路网的文件**：切到**德国**节点下 Geofabrik 中国 PBF（1.67GB），用 osmium 过滤 `highway=*` 得路网、过滤 amenity/shop/tourism 等得 POI；不必再折腾 BNU/Overture。
- **如果必须用 Overture**：切**美国西海岸**，用 bbox 只取重庆 `place`；它只解决 POI，路网仍建议 OSM PBF 或已有 GDB。
- **ScienceDB SSP**：已按“2025 GDP 投影”需求下载 **V5（页面标题 `_v2`）/ China / GDP gridded / 1km / SSP2**；如果最终采纳“2025 GDP 不展示”的口径，则不要在等权时序因子中使用该投影，只保留为备查。
- 已有 **GDB 1:250 万道路**可继续作为历史时段道路来源；高精度 OSM 只适合现状/2025。POI 2014 年前无免费逐年来源，2000/2005/2010 只能不用或说明替代。

## 六、2026-12-25 德国节点下载结果

- **成功**：Geofabrik 重庆市级 OSM 提取（比全国包小很多）：
  - `原始数据/OSM/chongqing-latest.osm.pbf`（30.55 MB；100.7s，约 0.30 MB/s）
  - `原始数据/OSM/chongqing-latest-free.gpkg.zip`（71.20 MB；第一次超时，重试成功，约 0.78 MB/s）
  - 已解压 `chongqing.gpkg`（130.79 MB；WGS84）；图层：`gis_osm_pois_free` 7,764、`gis_osm_places_free` 3,719、`gis_osm_roads_free` 157,995、`gis_osm_waterways_free` 4,193、`gis_osm_railways_free` 12,853、`gis_osm_buildings_a_free` 34,434。
  - 详情见 `原始数据/OSM/README.md`；数据截至 2026-12-24，**当前快照**，不是历史逐年。
- **失败（3 次后放弃）**：北师大 OSM POI FTP（端口 21）在德国节点下 3 次均连接超时；不再尝试，改用 OSM `gis_osm_pois_free`（当前快照）。
- **已下载**：ScienceDB SSP v2 的中国 GDP 投影（见第七节）；RESDC GDP 无新增（2000–2020 已有，2025 无公开实测）。

## 七、2025 年 GDP 密度投影下载结果（2026-12-25，重庆直连，系统代理已停止）

- 选择：**V5**（页面标题 `_v2`，不是 V7 的 v3）/ `9中国人口经济格点数据_v2` / `SSPs_GDP_CHINA_v2` / `SSP2.mat` / 1km / 2025。
- 原始文件：`原始数据/GDP/SSPs_GDP_CHINA_v2_SSP2.mat`；1,660,737,288 字节；SHA256 `00889CFD4D25C468EF4BCA2E3260AFD57B0AD629538D82C78099BB6A0FEA892E`；8 线程分段下载 246 秒（约 6.44 MB/s）。
- 矩阵：`SSP2` 为 10,925,902×19 double；第 1/2 列经度/纬度，第 3 列起为 2020、2025、…、2100（每 5 年）；2025 为第 4 列（索引 3）。
- 单位：原始为 **亿元人民币（2020 年价）/1km 格点**；×10000 换算为 **万元/km²**（与 RESDC 一致）。
- 提取结果：`清洗后的数据/GDP/GDP_2025_SSP2_China_1km_2020price.tif`；4534×7391，EPSG:4326，0.00833333°，nodata=-9999；有效格点 10,922,443；栅格合计约 13,563,341,824 万元（约 135.63 万亿元，2020 年价）。
- 说明：这是 **SSP2 情景投影，不是 2025 实测**；仅作备选，若按“2025 不展示”口径则不用。原始矩阵有 3,459 行坐标取整后重复（约 0.03%），栅格重建时已覆盖；严格总量请回查 `.mat`。
- 详见 `原始数据/GDP/README.md` 与 `清洗后的数据/GDP/README.md`。
