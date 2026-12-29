-- =====================================================================
-- 重庆市土地利用变化特征挖掘可视化平台 · PostGIS 建库脚本
-- 坐标系：CGCS2000（地理坐标 EPSG:4490；面积统计建议投影 EPSG:4527 / Albers）
-- 说明：本脚本只建结构与字典种子数据；地类/区县等统计数值由分析管线在
--       真实数据到位后写入，脚本本身不编造任何统计数字。
-- =====================================================================

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS postgis_topology;

-- ---------------------------------------------------------------------
-- 0. 字典表
-- ---------------------------------------------------------------------

-- 六类地类（编码与渲染色与 README 一致）
CREATE TABLE IF NOT EXISTS dict_landuse_class (
    code        SMALLINT PRIMARY KEY,          -- 10/20/30/40/50/60
    name        TEXT NOT NULL,
    color       CHAR(7) NOT NULL,              -- '#RRGGBB'
    description TEXT
);

-- 六时相
CREATE TABLE IF NOT EXISTS dict_epoch (
    year        SMALLINT PRIMARY KEY           -- 2000/2005/2010/2015/2020/2025
);

-- 地理探测器七因子
CREATE TABLE IF NOT EXISTS dict_factor (
    id          SMALLINT PRIMARY KEY,
    name        TEXT NOT NULL,                 -- 高程/坡度/距河流/距道路/人口密度/GDP密度/夜间灯光
    unit        TEXT,
    description TEXT
);

-- 情景
CREATE TABLE IF NOT EXISTS dict_scenario (
    id          SMALLINT PRIMARY KEY,
    code        TEXT NOT NULL UNIQUE,          -- natural/farmland/ecological
    name        TEXT NOT NULL,                 -- 自然发展/耕地保护/生态优先
    description TEXT
);

-- 数据源元数据（追溯：每个数据集一条，记录来源/许可/是否已下载）
CREATE TABLE IF NOT EXISTS data_source (
    id            SERIAL PRIMARY KEY,
    name          TEXT NOT NULL,
    category      TEXT,                        -- DEM/影像/夜间灯光/POI/路网/人口/社会经济/参考地类
    source_url    TEXT,
    license       TEXT,
    resolution    TEXT,
    time_range    TEXT,
    coordinate    TEXT,
    downloaded    BOOLEAN DEFAULT FALSE,
    local_path    TEXT,
    note          TEXT,
    created_at    TIMESTAMPTZ DEFAULT now()
);

-- 重庆 38 区县（geom 由真实行政边界数据导入后回填，此处为空缺口）
CREATE TABLE IF NOT EXISTS district (
    code         SMALLINT PRIMARY KEY,         -- 1..38 平台内编号
    name         TEXT NOT NULL UNIQUE,
    region_group TEXT NOT NULL,                -- 中心城区/主城新区/渝东北/渝东南
    geom         geometry(MultiPolygon, 4490)
);

-- ---------------------------------------------------------------------
-- 1. 成果表（分析管线写入）
-- ---------------------------------------------------------------------

-- 区县/全市六类面积与占比（每时相每区县每地类一行；区县为空=全市）
CREATE TABLE IF NOT EXISTS landuse_stat (
    id          BIGSERIAL PRIMARY KEY,
    epoch       SMALLINT NOT NULL REFERENCES dict_epoch(year),
    district    SMALLINT REFERENCES district(code),   -- NULL=全市
    class       SMALLINT NOT NULL REFERENCES dict_landuse_class(code),
    area_km2    DOUBLE PRECISION,
    ratio       DOUBLE PRECISION,
    patch_count INTEGER,
    UNIQUE (epoch, district, class)
);

-- 转移矩阵（相邻/跨时相 地类→地类 面积）
CREATE TABLE IF NOT EXISTS landuse_transfer (
    id          BIGSERIAL PRIMARY KEY,
    from_epoch  SMALLINT NOT NULL,
    to_epoch    SMALLINT NOT NULL,
    from_class  SMALLINT NOT NULL,
    to_class    SMALLINT NOT NULL,
    area_km2    DOUBLE PRECISION,
    UNIQUE (from_epoch, to_epoch, from_class, to_class)
);

-- 动态度（区县尺度，K 与综合动态度 LC）
CREATE TABLE IF NOT EXISTS dynamic_degree (
    id          BIGSERIAL PRIMARY KEY,
    district    SMALLINT REFERENCES district(code),
    from_epoch  SMALLINT NOT NULL,
    to_epoch    SMALLINT NOT NULL,
    class       SMALLINT REFERENCES dict_landuse_class(code),  -- NULL=综合 LC
    k_value     DOUBLE PRECISION,
    UNIQUE (district, from_epoch, to_epoch, class)
);

-- 景观格局指数（NP/PD/LPI/LSI/SHDI/AI 等，区县尺度）
CREATE TABLE IF NOT EXISTS landscape_metric (
    id          BIGSERIAL PRIMARY KEY,
    epoch       SMALLINT NOT NULL,
    district    SMALLINT REFERENCES district(code),
    class       SMALLINT REFERENCES dict_landuse_class(code),  -- NULL=景观水平
    metric      TEXT NOT NULL,                  -- np/pd/lpi/lsi/shdi/ai/contag
    value       DOUBLE PRECISION,
    UNIQUE (epoch, district, class, metric)
);

-- 冷热点探测结果（Getis-Ord Gi* 或核密度）
CREATE TABLE IF NOT EXISTS hotspot_result (
    id          BIGSERIAL PRIMARY KEY,
    epoch       SMALLINT NOT NULL,
    class       SMALLINT REFERENCES dict_landuse_class(code),
    method      TEXT NOT NULL,                  -- getis_ord / kernel_density
    bin         TEXT,                           -- 冷/热分级标签
    geom        geometry(Geometry, 4490)
);

-- 地理探测器结果（因子探测 q 值 + 交互探测）
CREATE TABLE IF NOT EXISTS geodetector_result (
    id          BIGSERIAL PRIMARY KEY,
    epoch       SMALLINT,
    factor_a    SMALLINT REFERENCES dict_factor(id),
    factor_b    SMALLINT REFERENCES dict_factor(id),  -- NULL=单因子探测
    interaction BOOLEAN DEFAULT FALSE,
    q_value     DOUBLE PRECISION,
    p_value     DOUBLE PRECISION,
    interaction_type TEXT,
    UNIQUE (epoch, factor_a, factor_b, interaction)
);

-- 情景模拟结果（2025 基期 → 2030 三情景 六类面积）
CREATE TABLE IF NOT EXISTS simulation_result (
    id          BIGSERIAL PRIMARY KEY,
    scenario    SMALLINT NOT NULL REFERENCES dict_scenario(id),
    target_year SMALLINT NOT NULL,             -- 2030
    class       SMALLINT NOT NULL REFERENCES dict_landuse_class(code),
    area_km2    DOUBLE PRECISION,
    UNIQUE (scenario, target_year, class)
);

-- 栅格资产登记（每期分类栅格 / DEM / 因子栅格 的文件元数据，用于 GeoServer 发布）
CREATE TABLE IF NOT EXISTS raster_asset (
    id          BIGSERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    category    TEXT,                          -- landuse/dem/factor/simulation
    epoch       SMALLINT,
    class_scheme TEXT,                         -- 六类 / 连续值
    file_path   TEXT,
    bbox        TEXT,
    srid        INTEGER DEFAULT 4490,
    resolution  DOUBLE PRECISION,
    nodata      DOUBLE PRECISION,
    created_at  TIMESTAMPTZ DEFAULT now()
);

-- 分类样本库（每类 ≥300，7:3 训练/验证）
CREATE TABLE IF NOT EXISTS sample_point (
    id          BIGSERIAL PRIMARY KEY,
    epoch       SMALLINT,
    class       SMALLINT REFERENCES dict_landuse_class(code),
    split       TEXT CHECK (split IN ('train','val')),
    geom        geometry(Point, 4490),
    source      TEXT
);

-- ---------------------------------------------------------------------
-- 2. 字典种子数据
-- ---------------------------------------------------------------------

INSERT INTO dict_landuse_class (code, name, color, description) VALUES
  (10, '耕地',     '#FDE9A9', '水田、旱地等耕作土地'),
  (20, '林地',     '#1A9850', '有林地、灌木林、疏林等'),
  (30, '草地',     '#A6D96A', '天然草地、人工草地'),
  (40, '水域',     '#2166AC', '河流、湖泊、水库坑塘等'),
  (50, '建设用地', '#D73027', '城镇、农村居民点、工矿交通用地'),
  (60, '未利用地', '#BDBDBD', '裸土、沙地、裸岩等')
ON CONFLICT (code) DO NOTHING;

INSERT INTO dict_epoch (year) VALUES (2000),(2005),(2010),(2015),(2020),(2025)
ON CONFLICT (year) DO NOTHING;

INSERT INTO dict_factor (id, name, unit, description) VALUES
  (1, '高程',       'm',     'DEM 高程'),
  (2, '坡度',       '°',     '由 DEM 计算'),
  (3, '距河流距离', 'm',     '到最近河网距离'),
  (4, '距道路距离', 'm',     '到最近路网距离'),
  (5, '人口密度',   '人/km²','人口密度栅格'),
  (6, 'GDP 密度',   '万元/km²','GDP 密度栅格'),
  (7, '夜间灯光强度','-',    'NPP-VIIRS/DMSP-OLS')
ON CONFLICT (id) DO NOTHING;

INSERT INTO dict_scenario (id, code, name, description) VALUES
  (1, 'natural',    '自然发展', '延续历史转移趋势，无政策约束'),
  (2, 'farmland',   '耕地保护', '限制耕地转出、划定基本农田'),
  (3, 'ecological', '生态优先', '限制林地/水域转出、加强生态修复')
ON CONFLICT (id) DO NOTHING;

INSERT INTO district (code, name, region_group) VALUES
  (1,'渝中区','中心城区'),(2,'大渡口区','中心城区'),(3,'江北区','中心城区'),
  (4,'沙坪坝区','中心城区'),(5,'九龙坡区','中心城区'),(6,'南岸区','中心城区'),
  (7,'北碚区','中心城区'),(8,'渝北区','中心城区'),(9,'巴南区','中心城区'),
  (10,'涪陵区','主城新区'),(11,'长寿区','主城新区'),(12,'江津区','主城新区'),
  (13,'合川区','主城新区'),(14,'永川区','主城新区'),(15,'南川区','主城新区'),
  (16,'綦江区','主城新区'),(17,'大足区','主城新区'),(18,'璧山区','主城新区'),
  (19,'铜梁区','主城新区'),(20,'潼南区','主城新区'),(21,'荣昌区','主城新区'),
  (22,'万州区','渝东北'),(23,'开州区','渝东北'),(24,'梁平区','渝东北'),
  (25,'城口县','渝东北'),(26,'丰都县','渝东北'),(27,'垫江县','渝东北'),
  (28,'忠县','渝东北'),(29,'云阳县','渝东北'),(30,'奉节县','渝东北'),
  (31,'巫山县','渝东北'),(32,'巫溪县','渝东北'),
  (33,'黔江区','渝东南'),(34,'武隆区','渝东南'),(35,'石柱土家族自治县','渝东南'),
  (36,'秀山土家族苗族自治县','渝东南'),(37,'酉阳土家族苗族自治县','渝东南'),
  (38,'彭水苗族土家族自治县','渝东南')
ON CONFLICT (code) DO NOTHING;

-- ---------------------------------------------------------------------
-- 3. 索引与初始数据源登记
-- ---------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_landuse_stat_epoch ON landuse_stat(epoch);
CREATE INDEX IF NOT EXISTS idx_landuse_transfer_pair ON landuse_transfer(from_epoch, to_epoch);
CREATE INDEX IF NOT EXISTS idx_district_geom ON district USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_hotspot_geom ON hotspot_result USING GIST (geom);

-- 登记已到位/待获取的数据源（仅元数据，不编造数据值）
INSERT INTO data_source (name, category, source_url, license, resolution, time_range, coordinate, downloaded, local_path, note) VALUES
  ('ASTER GDEM V3 30m', 'DEM', 'https://www.gscloud.cn/', '免费(标注来源)', '30m', '静态', 'WGS84→CGCS2000', TRUE, '../数据集/原始数据/DEM_GDEMV3_30m/', '已下载 30 幅(105-111E,28-33N)'),
  ('长江经济带100m人口密度', '人口', 'https://www.geodata.cn/data/datadetails.html?dataguid=179778756881034&docid=18', '订单审核', '100m', '2000-2020', '待统一', FALSE, NULL, '需登录加入数据订单审核'),
  ('天地图测绘成果目录', '影像/DEM/地形图', 'https://mulu.tianditu.gov.cn/', '统一身份认证', '多级', '多期', 'CGCS2000', FALSE, NULL, '需 oauth 登录后申请'),
  ('Landsat 5/7/8/9', '影像', 'https://earthengine.google.com/', '免费', '30m', '2000-2025', 'WGS84', FALSE, NULL, 'GEE 云端合成'),
  ('Sentinel-2 L2A', '影像', 'https://dataspace.copernicus.eu/', '免费', '10m', '2015-2025', 'WGS84', FALSE, NULL, 'GEE/CDSE'),
  ('NPP-VIIRS/DMSP-OLS 夜间灯光', '夜间灯光', 'https://eogdata.mines.edu/products/vnl/', '免费', '~500m', '1992-2023', 'WGS84', FALSE, NULL, 'NOAA/EOG'),
  ('CNLUCC/GlobeLand30 参考地类', '参考地类', 'https://www.resdc.cn/ / https://www.globallandcover.com/', '实名申请', '30m/1000m', '多期', '待统一', FALSE, NULL, '精度验证参考'),
  ('POI/路网', 'POI/路网', 'https://lbs.amap.com/ / https://download.geofabrik.de/', 'API/ODbL', '矢量', '多期', 'GCJ-02→CGCS2000', FALSE, NULL, '高德开放平台/OSM')
ON CONFLICT DO NOTHING;
