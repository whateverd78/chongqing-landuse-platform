# -*- coding: utf-8 -*-
"""SQLAlchemy 模型层：与 db/init.sql 的 15 张表一一对应。

类型约定（与 init.sql 严格一致）：
- 数值列用 Float（对应 PostgreSQL DOUBLE PRECISION）；
- 几何列用 geoalchemy2.Geometry，统一 srid=4490（CGCS2000 地理坐标）；
- 枚举字符串（如样本 split）用 String，不用 Enum 类型。
"""
from geoalchemy2 import Geometry

from app.extensions import db


# ---------------------------------------------------------------------------
# 0. 字典表
# ---------------------------------------------------------------------------

class DictLanduseClass(db.Model):
    """六类地类字典（10/20/30/40/50/60）。"""

    __tablename__ = "dict_landuse_class"

    code = db.Column(db.SmallInteger, primary_key=True)   # 地类编码
    name = db.Column(db.Text, nullable=False)             # 地类名称
    color = db.Column(db.String(7), nullable=False)       # 渲染色 '#RRGGBB'
    description = db.Column(db.Text)                      # 说明


class DictEpoch(db.Model):
    """六时相字典（2000/2005/2010/2015/2020/2025）。"""

    __tablename__ = "dict_epoch"

    year = db.Column(db.SmallInteger, primary_key=True)   # 时相年份


class DictFactor(db.Model):
    """地理探测器七因子字典。"""

    __tablename__ = "dict_factor"

    id = db.Column(db.SmallInteger, primary_key=True)     # 因子编号 1..7
    name = db.Column(db.Text, nullable=False)             # 因子名称
    unit = db.Column(db.Text)                             # 单位
    description = db.Column(db.Text)                      # 说明


class DictScenario(db.Model):
    """PLUS 三情景字典。"""

    __tablename__ = "dict_scenario"

    id = db.Column(db.SmallInteger, primary_key=True)     # 情景编号 1..3
    code = db.Column(db.Text, nullable=False, unique=True)  # natural/farmland/ecological
    name = db.Column(db.Text, nullable=False)             # 情景名称
    description = db.Column(db.Text)                      # 情景说明


class DataSource(db.Model):
    """数据源元数据（来源/许可/是否已下载，用于追溯）。"""

    __tablename__ = "data_source"

    id = db.Column(db.Integer, primary_key=True)          # SERIAL
    name = db.Column(db.Text, nullable=False)
    category = db.Column(db.Text)                         # DEM/影像/夜间灯光/POI/路网/人口/社会经济/参考地类
    source_url = db.Column(db.Text)
    license = db.Column(db.Text)
    resolution = db.Column(db.Text)
    time_range = db.Column(db.Text)
    coordinate = db.Column(db.Text)
    downloaded = db.Column(db.Boolean, default=False, server_default=db.text("FALSE"))
    local_path = db.Column(db.Text)
    note = db.Column(db.Text)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now())


class District(db.Model):
    """重庆 38 区县（geom 由真实行政边界数据导入后回填）。"""

    __tablename__ = "district"

    code = db.Column(db.SmallInteger, primary_key=True)   # 平台内编号 1..38
    name = db.Column(db.Text, nullable=False, unique=True)
    region_group = db.Column(db.Text, nullable=False)     # 中心城区/主城新区/渝东北/渝东南
    geom = db.Column(Geometry(geometry_type="MultiPolygon", srid=4490))


# ---------------------------------------------------------------------------
# 1. 成果表（分析管线写入）
# ---------------------------------------------------------------------------

class LanduseStat(db.Model):
    """区县/全市六类面积与占比（district 为 NULL 表示全市）。"""

    __tablename__ = "landuse_stat"
    __table_args__ = (db.UniqueConstraint("epoch", "district", "class"),)

    id = db.Column(db.BigInteger, primary_key=True)       # BIGSERIAL
    epoch = db.Column(db.SmallInteger, db.ForeignKey("dict_epoch.year"), nullable=False)
    district = db.Column(db.SmallInteger, db.ForeignKey("district.code"))  # NULL=全市
    class_ = db.Column("class", db.SmallInteger, db.ForeignKey("dict_landuse_class.code"), nullable=False)
    area_km2 = db.Column(db.Float)                        # 面积 km²
    ratio = db.Column(db.Float)                           # 占比
    patch_count = db.Column(db.Integer)                   # 斑块数


class LanduseTransfer(db.Model):
    """转移矩阵：相邻/跨时相 地类→地类 面积。"""

    __tablename__ = "landuse_transfer"
    __table_args__ = (db.UniqueConstraint("from_epoch", "to_epoch", "from_class", "to_class"),)

    id = db.Column(db.BigInteger, primary_key=True)
    from_epoch = db.Column(db.SmallInteger, nullable=False)
    to_epoch = db.Column(db.SmallInteger, nullable=False)
    from_class = db.Column(db.SmallInteger, nullable=False)
    to_class = db.Column(db.SmallInteger, nullable=False)
    area_km2 = db.Column(db.Float)


class DynamicDegree(db.Model):
    """动态度（区县尺度，K 值与综合动态度 LC）。"""

    __tablename__ = "dynamic_degree"
    __table_args__ = (db.UniqueConstraint("district", "from_epoch", "to_epoch", "class"),)

    id = db.Column(db.BigInteger, primary_key=True)
    district = db.Column(db.SmallInteger, db.ForeignKey("district.code"))
    from_epoch = db.Column(db.SmallInteger, nullable=False)
    to_epoch = db.Column(db.SmallInteger, nullable=False)
    class_ = db.Column("class", db.SmallInteger, db.ForeignKey("dict_landuse_class.code"))  # NULL=综合 LC
    k_value = db.Column(db.Float)


class LandscapeMetric(db.Model):
    """景观格局指数（NP/PD/LPI/LSI/SHDI/AI 等）。"""

    __tablename__ = "landscape_metric"
    __table_args__ = (db.UniqueConstraint("epoch", "district", "class", "metric"),)

    id = db.Column(db.BigInteger, primary_key=True)
    epoch = db.Column(db.SmallInteger, nullable=False)
    district = db.Column(db.SmallInteger, db.ForeignKey("district.code"))
    class_ = db.Column("class", db.SmallInteger, db.ForeignKey("dict_landuse_class.code"))  # NULL=景观水平
    metric = db.Column(db.Text, nullable=False)            # np/pd/lpi/lsi/shdi/ai/contag
    value = db.Column(db.Float)


class HotspotResult(db.Model):
    """冷热点探测结果（Getis-Ord Gi* 或核密度）。"""

    __tablename__ = "hotspot_result"

    id = db.Column(db.BigInteger, primary_key=True)
    epoch = db.Column(db.SmallInteger, nullable=False)
    class_ = db.Column("class", db.SmallInteger, db.ForeignKey("dict_landuse_class.code"))
    method = db.Column(db.Text, nullable=False)            # getis_ord / kernel_density
    bin = db.Column(db.Text)                               # 冷/热分级标签
    geom = db.Column(Geometry(geometry_type="Geometry", srid=4490))


class GeodetectorResult(db.Model):
    """地理探测器结果（单因子 q 值 + 交互探测）。"""

    __tablename__ = "geodetector_result"
    __table_args__ = (db.UniqueConstraint("epoch", "factor_a", "factor_b", "interaction"),)

    id = db.Column(db.BigInteger, primary_key=True)
    epoch = db.Column(db.SmallInteger)
    factor_a = db.Column(db.SmallInteger, db.ForeignKey("dict_factor.id"))
    factor_b = db.Column(db.SmallInteger, db.ForeignKey("dict_factor.id"))  # NULL=单因子探测
    interaction = db.Column(db.Boolean, default=False, server_default=db.text("FALSE"))
    q_value = db.Column(db.Float)
    p_value = db.Column(db.Float)
    interaction_type = db.Column(db.Text)


class SimulationResult(db.Model):
    """情景模拟结果（2025 基期 → 2030 三情景六类面积）。"""

    __tablename__ = "simulation_result"
    __table_args__ = (db.UniqueConstraint("scenario", "target_year", "class"),)

    id = db.Column(db.BigInteger, primary_key=True)
    scenario = db.Column(db.SmallInteger, db.ForeignKey("dict_scenario.id"), nullable=False)
    target_year = db.Column(db.SmallInteger, nullable=False)  # 2030
    class_ = db.Column("class", db.SmallInteger, db.ForeignKey("dict_landuse_class.code"), nullable=False)
    area_km2 = db.Column(db.Float)


class RasterAsset(db.Model):
    """栅格资产登记（每期分类栅格 / DEM / 因子栅格的文件元数据）。"""

    __tablename__ = "raster_asset"

    id = db.Column(db.BigInteger, primary_key=True)
    name = db.Column(db.Text, nullable=False)
    category = db.Column(db.Text)                          # landuse/dem/factor/simulation
    epoch = db.Column(db.SmallInteger)
    class_scheme = db.Column(db.Text)                      # 六类 / 连续值
    file_path = db.Column(db.Text)
    bbox = db.Column(db.Text)
    srid = db.Column(db.Integer, default=4490, server_default=db.text("4490"))
    resolution = db.Column(db.Float)
    nodata = db.Column(db.Float)
    created_at = db.Column(db.DateTime(timezone=True), server_default=db.func.now())


class SamplePoint(db.Model):
    """分类样本库（每类 ≥300，7:3 训练/验证）。"""

    __tablename__ = "sample_point"

    id = db.Column(db.BigInteger, primary_key=True)
    epoch = db.Column(db.SmallInteger)
    class_ = db.Column("class", db.SmallInteger, db.ForeignKey("dict_landuse_class.code"))
    split = db.Column(db.String(8))                        # train / val
    geom = db.Column(Geometry(geometry_type="Point", srid=4490))
    source = db.Column(db.Text)
