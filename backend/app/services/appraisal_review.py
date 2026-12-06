"""鉴定依据核对领域服务。

把「专家鉴定单」与「数字发布」之间缺失的核对能力补齐：

* 核对鉴定单依据，按结论状态区分 已确认可采用 / 草稿 / 未指派 / 空白结论 /
  待补证 / 真实待确认 / 数据读取失败，每类都给出原因与业务待办；
* 核对通过后取得一份「鉴定采用单」，冻结当时的鉴定结论快照，作为数字发布页
  实际公开版本说明的唯一依据；
* 同一发布采用申请对同一鉴定单的重试幂等，只产生一份采用单，且禁止跨册采用；
* 数字版本申请拆分公开范围：正文图像与已采用的材质说明可公开，待证年代只显示
  待证与可继续办理的待办，或登记整轮等待；
* 已刊行记录按实际采用单回查原结论；后续年代鉴定完成后只能另发「补充公开说明」，
  不改变已公开版本的原依据；未确认结论一律不得成为公开结论。
"""
from __future__ import annotations

import copy
import hashlib
from datetime import datetime
from typing import Any

from app.seed import SEED_COLLECTIONS, SEED_ROWS
from app.store import store

APP_COLLECTION = "publish_application"
ADOPTION_COLLECTION = "appraisal_adoption"
PUBLICATION_COLLECTION = "publication_record"
SUPPLEMENT_COLLECTION = "publish_supplement"

# 这些值是“结论占位符”，不是已形成的鉴定结论。
PLACEHOLDER_CONCLUSIONS = {
    "", "待鉴定", "待定", "待补证", "待补充", "暂无", "暂无结论", "无结论",
    "tbd", "TBD", "…", "...", "（待填写）",
}

# 核对情形代码 → 中文情形名（前端与测试按稳定 code 分流处理）。
SITUATION_LABELS = {
    "confirmed": "鉴定结论已确认，可采用",
    "awaiting_supplement": "版本年代待补证",
    "pending_confirmation": "结论已提交，待确认",
    "blank_conclusion": "鉴定结论仍空",
    "draft": "鉴定单仍为草稿",
    "unassigned": "尚未指派鉴定专家",
    "withdrawn": "鉴定单已撤回",
    "read_failed": "鉴定数据读取失败",
    "not_found": "鉴定单不存在",
}

COMPONENT_LABELS = {
    "image": "正文图像",
    "material": "材质说明",
    "era": "版本年代说明",
    "other": "版本说明",
}


def _text(value: Any) -> str:
    return str(value or "").strip()


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def conclusion_fingerprint(order: dict[str, Any]) -> str:
    """对采用时的关键结论字段取指纹，便于回查时发现原结论是否被改写。"""
    raw = "|".join(
        [
            _text(order.get("status")),
            _text(order.get("鉴定结论")),
            _text(order.get("指派专家")),
            _text(order.get("完成日期")),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def classify_order(order: dict[str, Any] | None, *, force_read_failed: bool = False) -> dict[str, Any]:
    """对一张鉴定单做依据核对，返回稳定的情形分类、原因与业务待办。"""
    if order is None:
        return {
            "code": "not_found", "situation": SITUATION_LABELS["not_found"],
            "proof_state": "待证", "adoptable": False, "reason": "鉴定单不存在或已归档",
            "todo": {"kind": "not_found", "title": "鉴定单不存在", "action": "请刷新鉴定单列表后重试"},
        }

    # 1) 依据数据读取失败优先：依据包不可读时无法完成核对，属于技术待办（可重试）。
    read_failed = force_read_failed or _text(order.get("依据读取状态")) == "失败" or bool(order.get("读取失败"))
    if read_failed:
        return {
            "code": "read_failed",
            "situation": SITUATION_LABELS["read_failed"],
            "proof_state": "待证",
            "adoptable": False,
            "reason": _text(order.get("读取错误说明"))
            or "鉴定依据数据读取失败，暂时无法核对鉴定依据",
            "error_code": _text(order.get("读取错误码")) or "APPRAISAL_READ_FAILED",
            "retryable": True,
            "todo": {
                "kind": "retry_read",
                "title": "重试读取鉴定依据",
                "action": "重新读取鉴定依据包；若仍失败请联系鉴定数据源管理员",
                "owner": "编辑 / 系统管理员",
            },
        }

    status = _text(order.get("status"))
    conclusion = _text(order.get("鉴定结论"))
    expert = _text(order.get("指派专家"))
    assign_date = _text(order.get("指派日期"))
    finish_date = _text(order.get("完成日期"))
    supplement_items = [str(x).strip() for x in (order.get("补证清单") or []) if str(x).strip()]
    supplement_open = bool(supplement_items) and not bool(order.get("补证完成"))

    # 2) 已撤回的单据不能作为依据。
    if status == "已撤回":
        return {
            "code": "withdrawn", "situation": SITUATION_LABELS["withdrawn"],
            "proof_state": "待证", "adoptable": False,
            "reason": f"鉴定单 #{order.get('id')} 已撤回，其结论不能作为发布依据",
            "todo": {"kind": "reassign", "title": "重新登记鉴定单", "action": "如需该领域结论，请重新登记并指派专家"},
        }

    # 3) 草稿 / 未指派：登记指派环节尚未完成。
    missing: list[str] = []
    if status == "草稿":
        missing.append("鉴定单仍为草稿，尚未提交")
    if not expert:
        missing.append("尚未指派鉴定专家")
    if missing:
        code = "unassigned" if not expert else "draft"
        return {
            "code": code,
            "situation": SITUATION_LABELS[code],
            "proof_state": "待证",
            "adoptable": False,
            "reason": "；".join(missing) + f"（古籍 {order.get('古籍编号', '')}，领域 {order.get('鉴定领域', '')}）",
            "todo": {
                "kind": "assign_expert",
                "title": "完成登记与专家指派",
                "action": "在专家鉴定模块补全指派专家并提交鉴定单，形成正式鉴定流程",
                "owner": "协调员",
            },
        }

    # 4) 已指派但专家要求补证、实质年代结论尚未形成。
    if supplement_open or (conclusion == "待补证" and supplement_items):
        detail = "；".join(supplement_items) if supplement_items else "需补充鉴定证据"
        return {
            "code": "awaiting_supplement",
            "situation": SITUATION_LABELS["awaiting_supplement"],
            "proof_state": "待证",
            "adoptable": False,
            "reason": (
                f"已指派{expert}（指派日期 {assign_date or '未填'}），但鉴定结论尚未形成："
                f"{conclusion or '无结论'}。待补证事项：{detail}"
            ),
            "supplement_items": supplement_items,
            "todo": {
                "kind": "supplement_evidence",
                "title": "继续办理补证并提交年代结论",
                "action": "按补证清单收集牌记/避讳/刻工材料，由专家提交实质鉴定结论",
                "owner": expert,
                "items": supplement_items,
            },
        }

    # 5) 结论空白或仍是占位值：结论仍空。
    if not conclusion or conclusion in PLACEHOLDER_CONCLUSIONS:
        return {
            "code": "blank_conclusion",
            "situation": SITUATION_LABELS["blank_conclusion"],
            "proof_state": "待证",
            "adoptable": False,
            "reason": (
                f"鉴定单已指派{expert}（指派日期 {assign_date or '未填'}），但鉴定结论为空或占位值"
                f"「{conclusion or '空白'}」，完成日期 {finish_date or '未填'}；尚无可公开的鉴定结论"
            ),
            "todo": {
                "kind": "fill_conclusion",
                "title": "催办专家填写鉴定结论",
                "action": "联系指派专家提交非空实质结论，再由协调员确认",
                "owner": expert,
            },
        }

    # 6) 有实质结论但单据尚未「已确认」：真实待确认。
    if status != "已确认":
        preview = conclusion if len(conclusion) <= 48 else conclusion[:48] + "…"
        return {
            "code": "pending_confirmation",
            "situation": SITUATION_LABELS["pending_confirmation"],
            "proof_state": "待证",
            "adoptable": False,
            "reason": (
                f"{expert}已提交鉴定结论「{preview}」，但鉴定单状态为「{status or '未知'}」，"
                "尚未经协调员确认；未确认结论不得成为公开结论"
            ),
            "todo": {
                "kind": "confirm_appraisal",
                "title": "协调员确认鉴定单",
                "action": "核对鉴定依据后在专家鉴定模块执行「提交鉴定单」，将单据确认为已确认",
                "owner": _text(order.get("协调员")) or "协调员",
            },
        }

    # 7) 已确认且结论非空、非占位：唯一可采用情形。
    return {
        "code": "confirmed",
        "situation": SITUATION_LABELS["confirmed"],
        "proof_state": "已证实",
        "adoptable": True,
        "reason": f"鉴定单状态为「已确认」，且鉴定结论内容非空（{len(conclusion)}字），可作为公开版本说明依据",
        "todo": None,
    }


def infer_component(order: dict[str, Any], override: str | None = None) -> str:
    """根据鉴定领域推断该采用单支撑发布申请中的哪个公开组件。"""
    if override:
        if override in COMPONENT_LABELS:
            return override
        if override in ("材质说明",):
            return "material"
        if override in ("版本年代", "版本年代说明", "年代说明"):
            return "era"
        if override in ("正文图像", "图像"):
            return "image"
    domain = _text(order.get("鉴定领域"))
    if any(k in domain for k in ("材质", "纸张", "纤维", "装帧")):
        return "material"
    if any(k in domain for k in ("年代", "版本", "版本学", "断代")):
        return "era"
    return "other"


class AppraisalReviewService:
    """鉴定依据核对 + 鉴定采用单 + 数字发布范围与补充公开。"""

    # ---------- 基础读取 ----------

    def _collection(self, name: str) -> list[dict[str, Any]]:
        return store.rows(name)

    def _next_no(self, rows: list[dict[str, Any]], prefix: str, field: str = "单号") -> str:
        date_part = datetime.now().strftime("%Y%m%d")
        seq = len(rows) + 1
        existing = {str(r.get(field, "")) for r in rows}
        while f"{prefix}-{date_part}-{seq:03d}" in existing:
            seq += 1
        return f"{prefix}-{date_part}-{seq:03d}"

    def _book_name(self, book_no: str) -> str:
        for book in store.rows("book"):
            if _text(book.get("馆藏编号")) == book_no:
                return _text(book.get("书名"))
        return ""

    def get_order(self, order_id: int) -> dict[str, Any] | None:
        return store.find("expert", order_id)

    def basis_items(self, order: dict[str, Any]) -> list[dict[str, Any]]:
        """鉴定依据核对清单：逐项标明内容是否齐备。"""
        items: list[dict[str, Any]] = [
            {"项": "鉴定单编号", "内容": f"EXPERT#{order.get('id')}", "齐备": True},
            {"项": "所属古籍", "内容": f"{order.get('古籍编号', '')} {self._book_name(_text(order.get('古籍编号')))}".strip(),
             "齐备": bool(_text(order.get("古籍编号")))},
            {"项": "鉴定领域", "内容": _text(order.get("鉴定领域")), "齐备": bool(_text(order.get("鉴定领域")))},
            {"项": "指派专家", "内容": _text(order.get("指派专家")) or "未指派",
             "齐备": bool(_text(order.get("指派专家")))},
            {"项": "指派日期", "内容": _text(order.get("指派日期")) or "未填",
             "齐备": bool(_text(order.get("指派日期")))},
            {"项": "鉴定结论", "内容": _text(order.get("鉴定结论")) or "空白",
             "齐备": _text(order.get("鉴定结论")) not in PLACEHOLDER_CONCLUSIONS},
            {"项": "完成日期", "内容": _text(order.get("完成日期")) or "未填",
             "齐备": bool(_text(order.get("完成日期")))},
            {"项": "依据材料", "内容": _text(order.get("依据材料")) or "未登记依据材料",
             "齐备": bool(_text(order.get("依据材料")))},
        ]
        supplements = order.get("补证清单") or []
        if supplements:
            items.append({
                "项": "补证清单",
                "内容": "；".join(str(x) for x in supplements),
                "齐备": bool(order.get("补证完成")),
            })
        return items

    def verify_order(
        self, order_id: int, *, retry: bool = False, force_read_failed: bool = False
    ) -> dict[str, Any] | None:
        order = self.get_order(order_id)
        if order is None:
            return None
        result = classify_order(order, force_read_failed=force_read_failed)
        if result["code"] == "read_failed" and retry:
            # 记录一次重试读取尝试，便于页面展示重试次数；失败仍按读取失败处理。
            with store.edit("expert") as records:
                target = next((r for r in records if r["id"] == order_id), None)
                if target is not None:
                    target["读取尝试次数"] = int(target.get("读取尝试次数", 0) or 0) + 1
                    target["最后读取时间"] = _now()
            order = self.get_order(order_id) or order
            result = classify_order(order, force_read_failed=force_read_failed)
            result["retry_attempts"] = int(order.get("读取尝试次数", 0) or 0)
        result["order"] = order
        result["basis_items"] = self.basis_items(order)
        result["book_name"] = self._book_name(_text(order.get("古籍编号")))
        return result

    def list_orders(
        self, *, book_no: str | None = None, keyword: str | None = None
    ) -> list[dict[str, Any]]:
        rows = list(store.rows("expert"))
        if book_no:
            rows = [r for r in rows if _text(r.get("古籍编号")) == book_no.strip()]
        if keyword:
            kw = keyword.strip().casefold()
            rows = [
                r for r in rows
                if kw in _text(r.get("鉴定领域")).casefold()
                or kw in _text(r.get("指派专家")).casefold()
                or kw in _text(r.get("鉴定结论")).casefold()
                or kw in _text(r.get("古籍编号")).casefold()
            ]
        enriched = []
        for order in rows:
            verdict = classify_order(order)
            enriched.append({
                **order,
                "核对状态": verdict["situation"],
                "核对代码": verdict["code"],
                "待证": verdict["proof_state"] == "待证",
                "可采用": verdict["adoptable"],
                "核对原因": verdict["reason"],
                "待办": verdict["todo"],
            })
        return enriched

    # ---------- 鉴定采用单 ----------

    def list_adoptions(self) -> list[dict[str, Any]]:
        return list(store.rows(ADOPTION_COLLECTION))

    def get_adoption(self, adoption_no: str) -> dict[str, Any] | None:
        return next((a for a in self.list_adoptions() if a.get("采用单号") == adoption_no), None)

    def _find_adoption_idempotent(
        self, *, key: str | None, app_no: str, order_id: int
    ) -> dict[str, Any] | None:
        for adoption in self.list_adoptions():
            if key and adoption.get("幂等键") == key:
                return adoption
            if adoption.get("发布申请号") == app_no and int(adoption.get("鉴定单id", -1)) == order_id:
                return adoption
        return None

    def _issue_adoption(
        self,
        order: dict[str, Any],
        *,
        app_no: str,
        operator: str,
        idem_key: str | None = None,
        purpose: str = "首轮发布",
        component_override: str | None = None,
        remark: str | None = None,
        expected_book: str | None = None,
    ) -> tuple[dict[str, Any], bool]:
        """在调用方已完成资格校验后落一份采用单；按 (申请号, 鉴定单) / 幂等键去重。"""
        order_id = int(order["id"])
        order_book = _text(order.get("古籍编号"))
        if expected_book and expected_book != order_book:
            raise ValueError(
                f"鉴定单 #{order_id} 属于 {order_book}，与本次采用的目标册 {expected_book} 不一致，禁止跨册采用"
            )
        existing = self._find_adoption_idempotent(key=idem_key, app_no=app_no, order_id=order_id)
        if existing is not None:
            return existing, True

        component = infer_component(order, component_override)
        conclusion = _text(order.get("鉴定结论"))
        snapshot = {
            "鉴定单id": order_id,
            "status": _text(order.get("status")),
            "鉴定领域": _text(order.get("鉴定领域")),
            "鉴定结论": conclusion,
            "指派专家": _text(order.get("指派专家")),
            "完成日期": _text(order.get("完成日期")),
            "依据材料": _text(order.get("依据材料")),
            "冻结时间": _now(),
            "结论指纹": conclusion_fingerprint(order),
        }
        label = COMPONENT_LABELS[component]
        public_text = f"{label}（依据鉴定采用单所采用的{_text(order.get('鉴定领域'))}结论）：{conclusion}"
        key = idem_key or f"{app_no}#EX{order_id}"
        with store.edit(ADOPTION_COLLECTION) as rows:
            adoption_no = self._next_no(rows, "ADOPT")
            adoption = {
                "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
                "采用单号": adoption_no,
                "幂等键": key,
                "发布申请号": app_no,
                "用途": purpose,
                "古籍编号": order_book,
                "古籍名称": self._book_name(order_book),
                "鉴定单id": order_id,
                "鉴定领域": _text(order.get("鉴定领域")),
                "指派专家": _text(order.get("指派专家")),
                "适用组件": component,
                "适用组件名称": label,
                "核对人": operator or "编辑",
                "核对时间": _now(),
                "核对依据": self.basis_items(order),
                "采用结论快照": snapshot,
                "公开版本说明": public_text,
                "状态": "已采用",
                "备注": remark or "",
            }
            rows.append(adoption)
        return adoption, False

    def create_adoption(self, payload: dict[str, Any]) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None]:
        """编辑选择鉴定单核对依据后取得鉴定采用单（含跨册与幂等校验）。"""
        order_id = int(payload.get("鉴定单id") or 0)
        order = self.get_order(order_id)
        if order is None:
            return None, f"鉴定单 {order_id} 不存在或已归档", None

        verdict = classify_order(
            order, force_read_failed=bool(payload.get("模拟读取失败"))
        )
        if not verdict["adoptable"]:
            return None, f"鉴定依据核对未通过（{verdict['situation']}）：{verdict['reason']}", verdict

        app_no = _text(payload.get("发布申请号")) or f"DIRECT-EX{order_id}"
        expected_book = _text(payload.get("古籍编号")) or None

        app = next((a for a in self.list_applications() if a.get("申请号") == app_no), None)
        if payload.get("发布申请号") and app is None:
            return None, f"发布采用申请 {app_no} 不存在，请先提交数字版本申请", verdict
        if app is not None:
            expected_book = expected_book or _text(app.get("古籍编号"))
            if _text(app.get("古籍编号")) != _text(order.get("古籍编号")):
                return None, (
                    f"跨册采用被拦截：鉴定单 #{order_id} 属于 {order.get('古籍编号')}"
                    f"（{self._book_name(_text(order.get('古籍编号')))}），"
                    f"发布申请 {app_no} 属于 {app.get('古籍编号')}"
                    f"（{app.get('书名', '')}）；不得将另一册鉴定结论作为甲册依据"
                ), verdict

        try:
            adoption, reused = self._issue_adoption(
                order,
                app_no=app_no,
                operator=_text(payload.get("核对人")) or "编辑",
                idem_key=_text(payload.get("幂等键")) or None,
                component_override=_text(payload.get("适用组件")) or None,
                remark=_text(payload.get("备注")) or None,
                expected_book=expected_book,
            )
        except ValueError as exc:
            return None, str(exc), verdict

        # 回写申请上的采用单列表（仅便利索引；详情始终按申请号实时关联）。
        if app is not None and adoption["采用单号"] not in (app.get("采用单号列表") or []):
            with store.edit(APP_COLLECTION) as rows:
                target = next((r for r in rows if r.get("申请号") == app_no), None)
                if target is not None:
                    target.setdefault("采用单号列表", []).append(adoption["采用单号"])

        if reused:
            return adoption, f"断线重试：同一份发布采用申请对该鉴定单只有一份鉴定采用单 {adoption['采用单号']}，已原样返回", verdict
        return adoption, f"鉴定依据核对通过，已取得鉴定采用单 {adoption['采用单号']}", verdict

    # ---------- 数字版本申请与公开范围 ----------

    def list_applications(self) -> list[dict[str, Any]]:
        return list(store.rows(APP_COLLECTION))

    def create_application(self, data: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        book_no = _text(data.get("古籍编号"))
        errors: list[str] = []
        if not book_no:
            errors.append("缺少必填字段：古籍编号")
        elif not any(_text(b.get("馆藏编号")) == book_no for b in store.rows("book")):
            errors.append(f"古籍编号 {book_no} 在古籍登记中未找到，请先登记古籍")
        if errors:
            return None, errors

        components = self._normalize_components(data)
        with store.edit(APP_COLLECTION) as rows:
            app_no = _text(data.get("申请号")) or self._next_no(rows, "PUBAPP", field="申请号")
            if any(r.get("申请号") == app_no for r in rows):
                return None, [f"发布申请号 {app_no} 已存在"]
            app = {
                "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
                "申请号": app_no,
                "古籍编号": book_no,
                "书名": _text(data.get("书名")) or self._book_name(book_no),
                "申请标题": _text(data.get("申请标题")) or f"{self._book_name(book_no)}数字版本发布申请",
                "编辑": _text(data.get("编辑")) or "编辑",
                "提交时间": _now(),
                "状态": "已提交",
                "文件大小": _text(data.get("文件大小")),
                "内容组件": components,
                "同意公开可独立核实部分": bool(data.get("同意公开可独立核实部分", True)),
                "备注": _text(data.get("备注")),
                "采用单号列表": [],
                "发布记录号": None,
            }
            rows.append(app)
        return app, []

    @staticmethod
    def _normalize_components(data: dict[str, Any]) -> dict[str, Any]:
        raw = data.get("内容组件")
        components: dict[str, Any] = {}
        if isinstance(raw, dict):
            for key, value in raw.items():
                components[str(key)] = value if isinstance(value, dict) else {"说明": str(value)}
        for canonical, field in (
            ("正文图像", "正文图像"),
            ("材质说明", "材质说明"),
            ("待证年代", "待证年代"),
        ):
            if canonical in components:
                continue
            value = data.get(field)
            if value is None or value == "":
                continue
            components[canonical] = value if isinstance(value, dict) else {"说明": str(value)}
        return components

    def _linked_era_order(self, app: dict[str, Any]) -> dict[str, Any] | None:
        comps = app.get("内容组件") or {}
        era = comps.get("待证年代") or comps.get("era") or {}
        if isinstance(era, str):
            era = {"说明": era}
        linked_id = era.get("关联鉴定单id") if isinstance(era, dict) else None
        if linked_id:
            order = self.get_order(int(linked_id))
            if order is not None:
                return order
        candidates = [
            r for r in store.rows("expert")
            if _text(r.get("古籍编号")) == _text(app.get("古籍编号"))
            and any(k in _text(r.get("鉴定领域")) for k in ("年代", "版本", "版本学", "断代"))
        ]
        if candidates:
            return sorted(candidates, key=lambda r: int(r.get("id", 0)))[-1]
        return None

    def _build_scope(self, app: dict[str, Any], adoptions: list[dict[str, Any]]) -> dict[str, Any]:
        book_no = _text(app.get("古籍编号"))
        comps = app.get("内容组件") or {}

        def component(name: str, alias: str) -> dict[str, Any]:
            value = comps.get(name) or comps.get(alias) or {}
            return value if isinstance(value, dict) else {"说明": str(value)}

        scope: dict[str, Any] = {}

        # 正文图像：以已确认扫描批次为可核实依据。
        img = component("正文图像", "image")
        scans = [
            r for r in store.rows("scan_batch")
            if _text(r.get("古籍编号")) == book_no and _text(r.get("status")) == "已确认"
        ]
        scan_refs = [
            f"扫描批次#{r.get('id')}：{r.get('扫描页数')}页/{r.get('分辨率')}（{r.get('扫描日期')}，{r.get('操作员')}）"
            for r in scans
        ]
        img_verified = bool(img.get("可独立核实", True)) and (
            bool(scans) or bool(img.get("扫描批次id")) or bool(img.get("页数")) or bool(img.get("说明"))
        )
        scope["正文图像"] = {
            "组件": "正文图像", "可公开": img_verified,
            "公开范围": _text(img.get("说明")) or ("；".join(scan_refs) or "正文图像"),
            "依据": scan_refs,
            "状态": "已核实，可公开" if img_verified else "待核实",
            "待证原因": None if img_verified else "缺少已确认扫描批次或图像清单，正文图像范围尚待核实",
            "待办": None if img_verified else {
                "kind": "verify_images", "title": "核实正文图像",
                "action": "核对扫描批次页数、分辨率与图像清单后确认公开范围",
            },
        }

        # 材质说明：必须由本申请名下、采用材质鉴定单的采用单支撑。
        mat = component("材质说明", "material")
        mat_adoptions = [a for a in adoptions if a.get("适用组件") == "material"]
        if mat_adoptions:
            adoption = mat_adoptions[-1]
            scope["材质说明"] = {
                "组件": "材质说明", "可公开": True,
                "公开范围": adoption["公开版本说明"],
                "依据采用单号": adoption["采用单号"], "依据鉴定单id": adoption["鉴定单id"],
                "冻结结论": adoption["采用结论快照"]["鉴定结论"],
                "状态": "已凭鉴定采用单确认，可公开",
                "待证原因": None, "待办": None,
            }
        else:
            linked_id = mat.get("关联鉴定单id")
            order = self.get_order(int(linked_id)) if linked_id else None
            if order is None:
                order = next(
                    (r for r in store.rows("expert")
                     if _text(r.get("古籍编号")) == book_no
                     and any(k in _text(r.get("鉴定领域")) for k in ("材质", "纸张", "纤维", "装帧"))),
                    None,
                )
            verdict = classify_order(order) if order is not None else None
            if verdict and verdict["code"] == "confirmed":
                todo = {"kind": "adopt_basis", "title": "核对材质鉴定依据并取得采用单",
                        "action": f"对鉴定单 #{order['id']}（{order.get('鉴定领域')}）执行鉴定依据核对，取得鉴定采用单"}
            elif verdict:
                todo = verdict["todo"]
            else:
                todo = {"kind": "register_material", "title": "登记材质鉴定",
                        "action": "先为该册登记并指派材质鉴定，形成已确认结论"}
            scope["材质说明"] = {
                "组件": "材质说明", "可公开": False,
                "公开范围": _text(mat.get("说明")) or "（编辑拟稿）",
                "关联鉴定单id": order.get("id") if order else None,
                "状态": verdict["situation"] if verdict else "未关联材质鉴定",
                "待证原因": verdict["reason"] if verdict else "材质说明尚未关联任何鉴定单",
                "待办": todo,
            }

        # 待证年代：原始轮次中一律不得作为结论公开，直到另发补充公开说明（或整轮等待后采用）。
        era = component("待证年代", "era")
        era_adoptions = [a for a in adoptions if a.get("适用组件") == "era"]
        if era_adoptions:
            adoption = era_adoptions[-1]
            scope["待证年代"] = {
                "组件": "版本年代", "可公开": True,
                "公开范围": adoption["公开版本说明"],
                "依据采用单号": adoption["采用单号"], "依据鉴定单id": adoption["鉴定单id"],
                "冻结结论": adoption["采用结论快照"]["鉴定结论"],
                "状态": "已凭鉴定采用单确认，可公开",
                "待证原因": None, "待办": None,
            }
        else:
            era_order = self._linked_era_order(app)
            verdict = classify_order(era_order) if era_order is not None else None
            confirmed_now = bool(verdict and verdict["code"] == "confirmed")
            scope["待证年代"] = {
                "组件": "版本年代", "可公开": False,
                "公开范围": _text(era.get("说明")) or "（编辑拟标注的年代，待鉴定）",
                "关联鉴定单id": era_order.get("id") if era_order else era.get("关联鉴定单id"),
                "状态": verdict["situation"] if verdict else "未关联年代鉴定",
                "待证原因": verdict["reason"] if verdict else "待证年代未关联版本年代鉴定单",
                "待办": verdict["todo"] if verdict else {
                    "kind": "register_era", "title": "登记版本年代鉴定",
                    "action": "为该册登记版本年代鉴定并指派专家",
                },
                "已完成可补充公开": confirmed_now,
            }
        return scope

    def _detect_conflict(self, app: dict[str, Any]) -> dict[str, Any]:
        era_order = self._linked_era_order(app)
        if era_order is None:
            return {"冲突": False}
        verdict = classify_order(era_order)
        open_statuses = {"已提交", "待核对", "冲突待处理", "整轮等待中"}
        arrived = verdict["code"] in ("pending_confirmation", "confirmed")
        if app.get("状态") in open_statuses and arrived and not app.get("发布记录号"):
            return {
                "冲突": True,
                "类型": "补证到达与刊行确认冲突",
                "说明": (
                    f"版本年代鉴定单 #{era_order['id']} 已有实质结论（{verdict['situation']}），"
                    "而本发布申请尚在刊行确认前；需在「先行刊行已核实范围+年代留待补充」与"
                    "「整轮等待年代确认」之间作出处理"
                ),
                "年代鉴定单id": era_order["id"],
                "年代核对": verdict,
                "可选处理": [
                    {"决策": "publish_verified", "名称": "先行刊行可核实部分",
                     "说明": "正文图像与已采用材质说明立即公开；待证年代保留待证并可随后发起补充公开说明"},
                    {"决策": "wait_round", "名称": "整轮等待",
                     "说明": "本轮暂不刊行，登记整轮等待事项，待年代鉴定确认后整轮办理"},
                ],
            }
        return {"冲突": False, "年代核对": verdict}

    def get_application_view(self, app_no: str) -> dict[str, Any] | None:
        app = next((a for a in self.list_applications() if a.get("申请号") == app_no), None)
        if app is None:
            return None
        adoptions = [a for a in self.list_adoptions() if a.get("发布申请号") == app_no]
        scope = self._build_scope(app, adoptions)
        conflict = self._detect_conflict(app)
        publication = next(
            (p for p in self.list_publications() if p.get("申请号") == app_no), None
        )
        todos: list[dict[str, Any]] = []
        for item in scope.values():
            if not item.get("可公开") and item.get("待办"):
                todos.append({"组件": item["组件"], **item["待办"]})
        if conflict.get("冲突"):
            todos.append({
                "组件": "刊行冲突", "kind": "resolve_conflict",
                "title": conflict["类型"], "action": "选择先行刊行可核实部分或整轮等待",
            })
        era_scope = scope.get("待证年代", {})
        supplement_available = bool(
            publication is not None and era_scope.get("已完成可补充公开")
            and not any(s.get("原申请号") == app_no for s in self.list_supplements())
        )
        return {
            **app,
            "adoptions": adoptions,
            "实际公开版本说明": "\n\n".join(a["公开版本说明"] for a in adoptions),
            "scope": scope,
            "conflict": conflict,
            "todos": todos,
            "supplement_available": supplement_available,
            "publication": publication,
        }

    # ---------- 刊行决策与发布记录 ----------

    def list_publications(self) -> list[dict[str, Any]]:
        return list(store.rows(PUBLICATION_COLLECTION))

    def list_supplements(self) -> list[dict[str, Any]]:
        return list(store.rows(SUPPLEMENT_COLLECTION))

    @staticmethod
    def _open_scope_text(scope: dict[str, Any]) -> str:
        public_parts = [name for name, item in scope.items() if item.get("可公开")]
        pending_parts = [name for name, item in scope.items() if not item.get("可公开")]
        text = "、".join(public_parts) or "无可公开组件"
        if pending_parts:
            text += f"；{'、'.join(pending_parts)}待证"
        return text

    def decide(
        self, app_no: str, decision: str, operator: str = "编辑", note: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        app = next((a for a in self.list_applications() if a.get("申请号") == app_no), None)
        if app is None:
            return None, f"发布申请 {app_no} 不存在"

        normalized = {
            "publish_verified": "publish", "publish": "publish",
            "resume_and_publish": "publish", "刊行": "publish",
            "wait_round": "wait", "wait": "wait", "整轮等待": "wait",
        }.get(decision.strip(), decision.strip())
        if normalized not in ("publish", "wait"):
            return None, f"未知刊行决策「{decision}」，支持 publish_verified 或 wait_round"

        existing = next((p for p in self.list_publications() if p.get("申请号") == app_no), None)
        if existing is not None:
            self._reconcile_publish_row(existing)
            return existing, (
                f"该申请已刊行（发布记录 {existing['发布记录号']}）；断线重试幂等返回原记录，"
                "未重复公开"
            )

        if normalized == "wait":
            era_order = self._linked_era_order(app)
            verdict = classify_order(era_order) if era_order is not None else None
            wait_item = {
                "类型": "whole_round_wait",
                "事项": "整轮等待版本年代鉴定完成后再办理刊行",
                "等待对象": f"鉴定单 #{era_order['id']}" if era_order else "版本年代鉴定",
                "当前状态": verdict["situation"] if verdict else "未关联",
                "原因": verdict["reason"] if verdict else "年代依据尚未就绪",
                "登记时间": _now(),
                "登记人": operator,
                "说明": note or "",
            }
            with store.edit(APP_COLLECTION) as rows:
                target = next((r for r in rows if r.get("申请号") == app_no), None)
                if target is not None:
                    target["状态"] = "整轮等待中"
                    target["整轮等待事项"] = wait_item
            view = self.get_application_view(app_no)
            return view, "已登记整轮等待事项：本轮暂不刊行，待年代鉴定结论确认后继续办理"

        # publish：凭采用单确定实际公开的版本说明。
        view = self.get_application_view(app_no)
        adoptions = view["adoptions"]
        if not adoptions:
            return None, "尚无鉴定采用单：请先对已确认且结论非空的鉴定单完成依据核对并取得采用单，再办理刊行"

        scope = view["scope"]
        scope_snapshot = {
            name: {
                "可公开": item.get("可公开"),
                "状态": item.get("状态"),
                "公开范围": item.get("公开范围"),
                "依据采用单号": item.get("依据采用单号"),
                "依据鉴定单id": item.get("依据鉴定单id"),
                "待证原因": item.get("待证原因"),
                "待办": item.get("待办"),
            }
            for name, item in scope.items()
        }
        pending_items = [
            {"组件": item.get("组件", name), "范围键": name,
             "原因": item.get("待证原因"), "待办": item.get("待办")}
            for name, item in scope.items() if not item.get("可公开")
        ]
        adoption_nos = [a["采用单号"] for a in adoptions]
        order_ids = [a["鉴定单id"] for a in adoptions]
        operator = operator or _text(app.get("编辑")) or "编辑"

        pub_rows = self.list_publications()
        pub_no = self._next_no(pub_rows, "PUBREC", field="发布记录号")
        publication = {
            "id": max((int(r.get("id", 0)) for r in pub_rows), default=0) + 1,
            "发布记录号": pub_no,
            "申请号": app_no,
            "古籍编号": app["古籍编号"],
            "书名": app.get("书名", ""),
            "刊行决策": "先行刊行可核实部分" if any(not i.get("可公开") for i in scope.values()) else "全范围刊行",
            "刊行人": operator,
            "刊行时间": _now(),
            "采用单号列表": adoption_nos,
            "依据鉴定单id列表": order_ids,
            "实际公开版本说明": view["实际公开版本说明"],
            "公开范围快照": scope_snapshot,
            "待证事项快照": pending_items,
            "备注": note or app.get("备注") or "",
        }
        # 先落通用数字发布行并取回其 id，再把回查锚点写入刊行记录。
        publish_id = self._write_publish_row(app, publication, scope, operator)
        publication["发布模块id"] = publish_id
        with store.edit(PUBLICATION_COLLECTION) as rows:
            rows.append(publication)

        with store.edit(APP_COLLECTION) as rows:
            target = next((r for r in rows if r.get("申请号") == app_no), None)
            if target is not None:
                target["状态"] = "已刊行"
                target["发布记录号"] = pub_no
                target["发布模块id"] = publish_id

        return publication, (
            f"已按鉴定采用单 {('、'.join(adoption_nos))} 刊行 {app['古籍编号']}；"
            f"可公开范围：{self._open_scope_text(scope)}"
        )

    def _write_publish_row(
        self, app: dict[str, Any], publication: dict[str, Any], scope: dict[str, Any], operator: str
    ) -> int:
        """在通用数字发布模块落一条发布记录，携带采用单回查锚点；原依据快照不可变。"""
        with store.edit("publish") as rows:
            publish_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
            row = {
                "id": publish_id,
                "status": "已确认",
                "pending": False,
                "abnormal": False,
                "古籍编号": app["古籍编号"],
                "文件大小": _text(app.get("文件大小")) or "按扫描文件实际大小",
                "开放范围": self._open_scope_text(scope),
                "发布平台": "馆藏数字平台",
                "发布人": operator,
                "发布日期": _today(),
                "审核状态": "已上线（凭鉴定采用单）",
                # 核对领域回查锚点
                "发布申请号": publication["申请号"],
                "发布记录号": publication["发布记录号"],
                "鉴定采用单号": "、".join(publication["采用单号列表"]),
                "依据鉴定单id": "、".join(str(i) for i in publication["依据鉴定单id列表"]),
                "版本说明": publication["实际公开版本说明"],
                "公开范围快照": publication["公开范围快照"],
                "待证事项": publication["待证事项快照"],
                "补充公开说明号": [],
            }
            rows.append(row)
        return publish_id

    def _reconcile_publish_row(self, publication: dict[str, Any]) -> None:
        """重试时若通用发布行缺失则补建，保证发布记录与刊行记录一致且不重复。"""
        publish_id = publication.get("发布模块id")
        if publish_id and store.find("publish", int(publish_id)):
            return
        app = next((a for a in self.list_applications() if a.get("申请号") == publication["申请号"]), None)
        if app is None:
            return
        scope = publication.get("公开范围快照") or {}
        with store.edit("publish") as rows:
            publish_id = max((int(r.get("id", 0)) for r in rows), default=0) + 1
            rows.append({
                "id": publish_id, "status": "已确认", "pending": False, "abnormal": False,
                "古籍编号": publication["古籍编号"], "文件大小": "按扫描文件实际大小",
                "开放范围": self._open_scope_text(scope), "发布平台": "馆藏数字平台",
                "发布人": publication.get("刊行人", "编辑"), "发布日期": _today(),
                "审核状态": "已上线（凭鉴定采用单）", "发布申请号": publication["申请号"],
                "发布记录号": publication["发布记录号"],
                "鉴定采用单号": "、".join(publication.get("采用单号列表", [])),
                "依据鉴定单id": "、".join(str(i) for i in publication.get("依据鉴定单id列表", [])),
                "版本说明": publication.get("实际公开版本说明", ""),
                "公开范围快照": scope, "待证事项": publication.get("待证事项快照", []),
                "补充公开说明号": [],
            })
        with store.edit(PUBLICATION_COLLECTION) as rows:
            target = next((r for r in rows if r.get("发布记录号") == publication["发布记录号"]), None)
            if target is not None:
                target["发布模块id"] = publish_id

    # ---------- 回查与补充公开说明 ----------

    def publication_trace(self, publish_id: int) -> dict[str, Any] | None:
        publish_row = store.find("publish", publish_id)
        if publish_row is None:
            return None
        publication = next(
            (p for p in self.list_publications() if int(p.get("发布模块id", -1)) == publish_id),
            None,
        )
        if publication is None:
            publication = next(
                (p for p in self.list_publications() if p.get("发布记录号") == publish_row.get("发布记录号")),
                None,
            )
        adoption_nos = (publication or {}).get("采用单号列表", []) or (
            _text(publish_row.get("鉴定采用单号")).split("、") if publish_row.get("鉴定采用单号") else []
        )
        basis_trace: list[dict[str, Any]] = []
        for no in adoption_nos:
            adoption = self.get_adoption(no)
            if adoption is None:
                continue
            order = self.get_order(int(adoption["鉴定单id"]))
            snap = adoption["采用结论快照"]
            current_fp = conclusion_fingerprint(order) if order else None
            basis_trace.append({
                "采用单号": no,
                "鉴定单id": adoption["鉴定单id"],
                "鉴定领域": adoption.get("鉴定领域"),
                "冻结原结论": snap.get("鉴定结论"),
                "冻结状态": snap.get("status"),
                "冻结时间": snap.get("冻结时间"),
                "结论指纹": snap.get("结论指纹"),
                "鉴定单当前状态": order.get("status") if order else "鉴定单已缺失",
                "当前结论": order.get("鉴定结论") if order else "",
                "当前结论指纹": current_fp,
                "原依据是否变化": bool(current_fp and current_fp != snap.get("结论指纹")),
            })
        supplements = [
            s for s in self.list_supplements()
            if int(s.get("原发布模块id", -1)) == publish_id
            or (publication and s.get("原发布记录号") == publication.get("发布记录号"))
        ]
        return {
            "发布记录": publish_row,
            "刊行记录": publication,
            "实际公开范围": (publication or {}).get("公开范围快照", publish_row.get("公开范围快照", {})),
            "原依据回查": basis_trace,
            "后续补充公开说明": supplements,
        }

    def create_supplement(
        self,
        order_id: int,
        *,
        operator: str = "编辑",
        text: str | None = None,
        idem_key: str | None = None,
        publish_record_no: str | None = None,
        publish_id: int | None = None,
    ) -> tuple[dict[str, Any] | None, str, dict[str, Any] | None]:
        """依据已完成（已确认且非空）的年代鉴定发起补充公开说明。

        未确认结论在此被硬拦截；补充说明使用新的鉴定采用单，绝不改写原刊行依据。
        """
        order = self.get_order(order_id)
        if order is None:
            return None, f"鉴定单 {order_id} 不存在或已归档", None
        verdict = classify_order(order)
        if not verdict["adoptable"]:
            return None, (
                f"不能发起补充公开说明：{verdict['situation']}。{verdict['reason']}；"
                "未确认结论不得成为公开结论"
            ), verdict

        original = None
        if publish_id is not None:
            original = next(
                (p for p in self.list_publications() if int(p.get("发布模块id", -1)) == int(publish_id)),
                None,
            )
        if original is None and publish_record_no:
            original = next(
                (p for p in self.list_publications() if p.get("发布记录号") == publish_record_no), None
            )
        if original is None:
            same_book = [p for p in self.list_publications() if p.get("古籍编号") == _text(order.get("古籍编号"))]
            original = same_book[-1] if same_book else None
        if original is None:
            return None, (
                f"该册（{order.get('古籍编号')}）尚无已刊行版本，无法发起补充公开说明；"
                "请先完成首轮可核实范围刊行"
            ), verdict

        if _text(original.get("古籍编号")) != _text(order.get("古籍编号")):
            return None, (
                f"跨册补充被拦截：年代鉴定单 #{order_id} 属于 {order.get('古籍编号')}，"
                f"而原刊行记录 {original['发布记录号']} 属于 {original.get('古籍编号')}"
            ), verdict

        deterministic_key = idem_key or f"SUP-{original['发布记录号']}-EX{order_id}"
        existing_sup = next(
            (s for s in self.list_supplements()
             if s.get("幂等键") == deterministic_key
             or (s.get("原发布记录号") == original["发布记录号"] and int(s.get("依据鉴定单id", -1)) == order_id)),
            None,
        )
        if existing_sup is not None:
            adoption = self.get_adoption(existing_sup["新采用单号"])
            return existing_sup, (
                f"断线重试：该补充公开说明 {existing_sup['补充说明号']} 已存在，"
                f"对应鉴定采用单 {existing_sup['新采用单号']}，未重复发布"
            ), adoption

        sup_app_no = f"{original['申请号']}-SUP-EX{order_id}"
        adoption, reused = self._issue_adoption(
            order,
            app_no=sup_app_no,
            operator=operator or "编辑",
            idem_key=deterministic_key,
            purpose="补充公开",
            expected_book=_text(original.get("古籍编号")),
        )
        if reused:
            # 采用单已存在但补充记录缺失（极端重试）：补建补充记录。
            pass

        public_text = _text(text) or adoption["公开版本说明"]
        with store.edit(SUPPLEMENT_COLLECTION) as rows:
            sup_no = self._next_no(rows, "SUP", field="补充说明号")
            supplement = {
                "id": max((int(r.get("id", 0)) for r in rows), default=0) + 1,
                "补充说明号": sup_no,
                "幂等键": deterministic_key,
                "原发布记录号": original["发布记录号"],
                "原发布模块id": original.get("发布模块id"),
                "原申请号": original["申请号"],
                "古籍编号": original["古籍编号"],
                "新采用单号": adoption["采用单号"],
                "依据鉴定单id": order_id,
                "鉴定领域": adoption.get("鉴定领域"),
                "补充公开文本": public_text,
                "冻结结论快照": adoption["采用结论快照"],
                "发起人": operator or "编辑",
                "发起时间": _now(),
                "状态": "已补充公开",
            }
            rows.append(supplement)

        # 在原发布行上仅追加补充说明号索引，不修改其版本说明与原依据。
        publish_id = original.get("发布模块id")
        if publish_id:
            with store.edit("publish") as rows:
                target = next((r for r in rows if r["id"] == int(publish_id)), None)
                if target is not None:
                    refs = target.setdefault("补充公开说明号", [])
                    if sup_no not in refs:
                        refs.append(sup_no)

        return supplement, (
            f"已依据已完成的{order.get('鉴定领域')}鉴定单 #{order_id} 发起补充公开说明 {sup_no}，"
            f"新鉴定采用单 {adoption['采用单号']}；原刊行版本依据保持不变"
        ), adoption

    # ---------- 场景总览与演示重置 ----------

    def scenario(self) -> dict[str, Any]:
        app_view = self.get_application_view("PUBAPP-JIA-01")
        orders = self.list_orders()
        by_id = {int(o["id"]): o for o in orders}
        return {
            "甲册": {
                "古籍编号": "BK-JIA-01",
                "book": next((b for b in store.rows("book") if b.get("馆藏编号") == "BK-JIA-01"), None),
                "材质鉴定单": by_id.get(3),
                "年代鉴定单": by_id.get(4),
                "发布申请": app_view,
                "采用单": [a for a in self.list_adoptions() if a.get("古籍编号") == "BK-JIA-01"],
                "刊行记录": [p for p in self.list_publications() if p.get("古籍编号") == "BK-JIA-01"],
                "补充说明": [s for s in self.list_supplements() if s.get("古籍编号") == "BK-JIA-01"],
            },
            "情形样例": {
                "读取失败": by_id.get(6),
                "结论仍空/占位": by_id.get(2),
                "真实待确认": by_id.get(7),
                "草稿未指派空白": by_id.get(8),
                "跨册已确认": by_id.get(5),
            },
            "全部鉴定单": orders,
        }

    def reset_demo(self) -> dict[str, Any]:
        """把全部模块与核对集合恢复到种子状态，便于反复演示甲册剧情。"""
        for name, rows in SEED_ROWS.items():
            with store.edit(name) as records:
                records.clear()
                records.extend(copy.deepcopy(rows))
        for name, rows in SEED_COLLECTIONS.items():
            with store.edit(name) as records:
                records.clear()
                records.extend(copy.deepcopy(rows))
        return {"ok": True, "message": "甲册鉴定依据核对演示数据已重置为初始状态"}


review_service = AppraisalReviewService()
