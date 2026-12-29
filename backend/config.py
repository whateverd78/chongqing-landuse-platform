# -*- coding: utf-8 -*-
"""后端配置：从 .env 读取 DATABASE_URL / GEOSERVER_URL / FLASK_ENV。

同时把「主程序」根目录加入 sys.path，使后端能复用
analysis/common/constants.py 中的共享常量（地类/时相/因子/情景/区县）。
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# 路径引导：backend/ 的上级即「主程序」根目录
# ---------------------------------------------------------------------------
BACKEND_DIR = Path(__file__).resolve().parent       # backend/
PROJECT_ROOT = BACKEND_DIR.parent                   # 主程序/
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 依次加载 backend/.env 与 主程序/.env（后者兜底，不覆盖已存在变量）
load_dotenv(BACKEND_DIR / ".env")
load_dotenv(PROJECT_ROOT / ".env", override=False)


class Config:
    """应用配置。"""

    # 数据库连接串（默认值与 .env.example / docker-compose 一致）
    SQLALCHEMY_DATABASE_URI = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg2://landuse:landuse123@127.0.0.1:5432/landuse",
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # 连接前探活，避免数据库重启后拿到失效连接；
    # connect_timeout 让「数据库未启动」时探活/接口快速失败（无 Docker 回退体验）
    SQLALCHEMY_ENGINE_OPTIONS = {
        "pool_pre_ping": True,
        "connect_args": {"connect_timeout": 1},
    }
    # 静态图层/PNG 由浏览器缓存，反复切换图层不重复下载
    SEND_FILE_MAX_AGE_DEFAULT = 3600

    # GeoServer 服务地址与工作区（图层命名 cq:landuse_<年份>）
    GEOSERVER_URL = os.getenv("GEOSERVER_URL", "http://127.0.0.1:8080/geoserver")
    GEOSERVER_WORKSPACE = os.getenv("GEOSERVER_WORKSPACE", "cq")

    FLASK_ENV = os.getenv("FLASK_ENV", "development")
