"""pytest 会话级隔离：每个测试会话使用全新的 SQLite 库与种子数据。

放在 tests/ 目录下，会在收集测试模块（其中 `from app.main import app`
会实例化全局 Store）之前设置 WORKBENCH_DB。
"""
from __future__ import annotations

import os
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_DB_PATH = _BACKEND_DIR / "runtime" / "pytest-workbench.sqlite3"
_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
if _DB_PATH.exists():
    _DB_PATH.unlink()
os.environ["WORKBENCH_DB"] = str(_DB_PATH)
