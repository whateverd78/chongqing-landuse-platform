# -*- coding: utf-8 -*-
"""Flask 扩展实例：SQLAlchemy 数据库句柄（独立模块，避免循环导入）。"""
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
