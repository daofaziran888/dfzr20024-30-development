"""鉴定依据核对路由：核对鉴定单 → 取得鉴定采用单 → 驱动数字发布范围与补充公开说明。

路由在资源路由之前注册，确保 /api/appraisal、/api/publish-applications、
/api/publications 等固定前缀不会被 /api/{module}/{entry_id} 抢先匹配。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.services.appraisal_review import review_service
from app.services.expert import ExpertService

router = APIRouter(prefix="/api", tags=["鉴定依据核对"])

expert_service = ExpertService()


class VerifyRequest(BaseModel):
    鉴定单id: int
    重试: bool = False
    模拟读取失败: bool = False


class ConclusionRequest(BaseModel):
    鉴定结论: str = Field(default="")
    完成日期: str | None = None
    依据材料: str | None = None
    补证完成: bool | None = None


class AdoptionRequest(BaseModel):
    鉴定单id: int
    发布申请号: str | None = None
    古籍编号: str | None = None
    核对人: str = "编辑"
    幂等键: str | None = None
    适用组件: str | None = None
    备注: str | None = None
    模拟读取失败: bool = False


class ApplicationRequest(BaseModel):
    古籍编号: str
    申请号: str | None = None
    申请标题: str | None = None
    编辑: str = "编辑"
    文件大小: str | None = None
    正文图像: Any = None
    材质说明: Any = None
    待证年代: Any = None
    内容组件: dict[str, Any] | None = None
    同意公开可独立核实部分: bool = True
    备注: str | None = None


class DecideRequest(BaseModel):
    决策: str
    操作人: str = "编辑"
    说明: str | None = None


class SupplementRequest(BaseModel):
    鉴定单id: int
    发布记录号: str | None = None
    发布模块id: int | None = None
    核对人: str = "编辑"
    补充说明文本: str | None = None
    幂等键: str | None = None


def _not_found(message: str) -> HTTPException:
    return HTTPException(status_code=404, detail=message)


# ---------- 鉴定单核对 ----------


@router.get("/appraisal/orders")
def list_appraisal_orders(古籍编号: str | None = None, keyword: str | None = None) -> dict[str, Any]:
    """鉴定单列表，附带核对情形、待证原因与业务待办（待证空态说明原因）。"""
    items = review_service.list_orders(book_no=古籍编号, keyword=keyword)
    return {"items": items, "total": len(items)}


@router.get("/appraisal/orders/{order_id}/verify")
def verify_appraisal_order(order_id: int, retry: bool = False) -> dict[str, Any]:
    """核对单张鉴定单的鉴定依据，返回分类、依据清单、原因与待办。"""
    result = review_service.verify_order(order_id, retry=retry)
    if result is None:
        raise _not_found(f"鉴定单 {order_id} 不存在或已归档")
    return {"ok": True, "verification": result}


@router.post("/appraisal/verify")
def verify_appraisal_order_post(payload: VerifyRequest) -> dict[str, Any]:
    """核对鉴定依据（POST 形式，供核对按钮与故障模拟使用）。"""
    result = review_service.verify_order(
        payload.鉴定单id, retry=payload.重试, force_read_failed=payload.模拟读取失败
    )
    if result is None:
        raise _not_found(f"鉴定单 {payload.鉴定单id} 不存在或已归档")
    return {"ok": True, "verification": result}


@router.post("/appraisal/orders/{order_id}/conclusion")
def submit_appraisal_conclusion(order_id: int, payload: ConclusionRequest) -> dict[str, Any]:
    """专家提交/补证后的鉴定结论；写入后单据进入待确认，仍需确认才成为已确认结论。"""
    entry, message = expert_service.submit_conclusion(order_id, payload.model_dump())
    return {"ok": entry is not None, "message": message, "entry": entry}


# ---------- 鉴定采用单 ----------


@router.post("/appraisal/adoptions")
def create_adoption(payload: AdoptionRequest) -> dict[str, Any]:
    """编辑选择鉴定单核对鉴定依据，核对通过后取得鉴定采用单（幂等、禁跨册）。"""
    adoption, message, verification = review_service.create_adoption(payload.model_dump())
    return {
        "ok": adoption is not None,
        "message": message,
        "adoption": adoption,
        "verification": verification,
        "reused": bool(adoption is not None and message.startswith("断线重试")),
    }


@router.get("/appraisal/adoptions")
def list_adoptions() -> dict[str, Any]:
    items = review_service.list_adoptions()
    return {"items": items, "total": len(items)}


@router.get("/appraisal/adoptions/{adoption_no}")
def get_adoption(adoption_no: str) -> dict[str, Any]:
    adoption = review_service.get_adoption(adoption_no)
    if adoption is None:
        raise _not_found(f"鉴定采用单 {adoption_no} 不存在")
    return adoption


# ---------- 数字版本发布申请 ----------


@router.post("/publish-applications")
def create_publish_application(payload: ApplicationRequest) -> dict[str, Any]:
    """登记数字版本申请（可同时包含正文图像、材质说明、待证年代与公开同意）。"""
    app, errors = review_service.create_application(payload.model_dump())
    if errors:
        return {"ok": False, "message": "；".join(errors), "application": None}
    return {"ok": True, "message": f"数字版本发布申请 {app['申请号']} 已提交", "application": app}


@router.get("/publish-applications")
def list_publish_applications() -> dict[str, Any]:
    items = review_service.list_applications()
    return {"items": items, "total": len(items)}


@router.get("/publish-applications/{app_no}")
def get_publish_application(app_no: str) -> dict[str, Any]:
    """发布页核心数据：凭鉴定采用单确定实际公开版本说明与分组件公开范围。"""
    view = review_service.get_application_view(app_no)
    if view is None:
        raise _not_found(f"发布申请 {app_no} 不存在")
    return view


@router.post("/publish-applications/{app_no}/decide")
def decide_publish_application(app_no: str, payload: DecideRequest) -> dict[str, Any]:
    """刊行冲突处理：先行刊行可核实部分 / 整轮等待；重试幂等不重复公开。"""
    result, message = review_service.decide(
        app_no, payload.决策, operator=payload.操作人, note=payload.说明
    )
    if result is None:
        return {"ok": False, "message": message, "publication": None}
    return {"ok": True, "message": message, "publication": result}


@router.post("/publish-applications/{app_no}/supplement")
def supplement_for_application(app_no: str, payload: SupplementRequest) -> dict[str, Any]:
    """在已刊行申请上，依据新完成的年代鉴定发起补充公开说明。"""
    view = review_service.get_application_view(app_no)
    if view is None:
        raise _not_found(f"发布申请 {app_no} 不存在")
    publication = view.get("publication") or {}
    supplement, message, adoption = review_service.create_supplement(
        payload.鉴定单id,
        operator=payload.核对人,
        text=payload.补充说明文本,
        idem_key=payload.幂等键,
        publish_record_no=publication.get("发布记录号"),
        publish_id=publication.get("发布模块id"),
    )
    return {
        "ok": supplement is not None,
        "message": message,
        "supplement": supplement,
        "adoption": adoption,
        "reused": bool(supplement is not None and message.startswith("断线重试")),
    }


# ---------- 刊行记录回查与补充说明 ----------


@router.get("/publications")
def list_publications() -> dict[str, Any]:
    items = review_service.list_publications()
    return {"items": items, "total": len(items)}


@router.get("/publications/{publish_id}/trace")
def publication_trace(publish_id: int) -> dict[str, Any]:
    """按实际采用的鉴定单回查原结论，并列出后续补充公开说明。"""
    trace = review_service.publication_trace(publish_id)
    if trace is None:
        raise _not_found(f"数字发布记录 {publish_id} 不存在")
    return trace


@router.get("/appraisal/supplements")
def list_supplements() -> dict[str, Any]:
    items = review_service.list_supplements()
    return {"items": items, "total": len(items)}


@router.post("/appraisal/supplements")
def create_supplement(payload: SupplementRequest) -> dict[str, Any]:
    """依据已完成鉴定发起补充公开说明（未确认结论硬拦截，幂等）。"""
    supplement, message, adoption = review_service.create_supplement(
        payload.鉴定单id,
        operator=payload.核对人,
        text=payload.补充说明文本,
        idem_key=payload.幂等键,
        publish_record_no=payload.发布记录号,
        publish_id=payload.发布模块id,
    )
    return {
        "ok": supplement is not None,
        "message": message,
        "supplement": supplement,
        "adoption": adoption,
        "reused": bool(supplement is not None and message.startswith("断线重试")),
    }


# ---------- 场景总览 / 演示重置 ----------


@router.get("/appraisal/scenario")
def appraisal_scenario() -> dict[str, Any]:
    """甲册剧情与三类待办情形的一站式数据，供核对工作台初始化。"""
    return review_service.scenario()


@router.post("/appraisal/reset-demo")
def reset_demo() -> dict[str, Any]:
    """重置甲册演示数据（同时恢复全部种子模块），便于反复演练与验收。"""
    return review_service.reset_demo()


# ---------- 资源式兼容别名 ----------
# 同一套核对能力同时挂到 /api/adoptions、/api/appraisal_adoption、
# /api/publish_applications 等资源路径，并兼容通用 {values: {...}} 登记报文，
# 方便按平台统一资源约定（GET 列表 / POST 登记）调用。

async def _body_or_values(request: Request) -> dict[str, Any]:
    body = await request.json()
    if isinstance(body, dict) and isinstance(body.get("values"), dict):
        return body["values"]
    return body if isinstance(body, dict) else {}


@router.get("/adoptions")
def alias_list_adoptions() -> dict[str, Any]:
    return list_adoptions()


@router.post("/adoptions")
async def alias_create_adoption(request: Request) -> dict[str, Any]:
    payload = AdoptionRequest.model_validate(await _body_or_values(request))
    return create_adoption(payload)


@router.get("/adoptions/{adoption_no}")
def alias_get_adoption(adoption_no: str) -> dict[str, Any]:
    return get_adoption(adoption_no)


@router.get("/appraisal_adoption")
def alias_module_list_adoptions() -> dict[str, Any]:
    return list_adoptions()


@router.post("/appraisal_adoption")
async def alias_module_create_adoption(request: Request) -> dict[str, Any]:
    payload = AdoptionRequest.model_validate(await _body_or_values(request))
    return create_adoption(payload)


@router.get("/appraisal_adoption/{item}")
def alias_module_get_adoption(item: str) -> dict[str, Any]:
    adoption = review_service.get_adoption(item)
    if adoption is None and item.isdigit():
        target_id = int(item)
        adoption = next(
            (a for a in review_service.list_adoptions() if int(a.get("id", 0)) == target_id), None
        )
    if adoption is None:
        raise _not_found(f"鉴定采用单 {item} 不存在")
    return adoption


@router.get("/publish_applications")
def alias_list_publish_applications() -> dict[str, Any]:
    return list_publish_applications()


@router.post("/publish_applications")
async def alias_create_publish_application(request: Request) -> dict[str, Any]:
    payload = ApplicationRequest.model_validate(await _body_or_values(request))
    return create_publish_application(payload)


@router.get("/publish_applications/{app_no}")
def alias_get_publish_application(app_no: str) -> dict[str, Any]:
    return get_publish_application(app_no)
