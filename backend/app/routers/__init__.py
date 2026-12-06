"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import appraisal, cross_module, resource

# 鉴定依据核对路由包含 /api/appraisal、/api/publish-applications、/api/publications
# 等固定前缀，必须排在通用资源路由之前，避免被 /api/{module}/{entry_id} 动态匹配。
ROUTERS = [cross_module, appraisal, resource]
