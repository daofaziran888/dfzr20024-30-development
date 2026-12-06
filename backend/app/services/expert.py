"""专家鉴定领域服务：日期验证，关联古籍。"""
from __future__ import annotations
from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store


class ExpertService(BaseModuleService):
    MODULE = "expert"
    ENTITY = "鉴定单"
    OPERATION_TERM = "提交确认"
    ACTION_HOLD = None
    LIST_FIELDS = ["古籍编号", "鉴定领域", "指派专家", "指派日期", "鉴定结论", "完成日期", "协调员"]
    REQUIRED_FIELDS = ["古籍编号", "鉴定领域", "指派专家"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"提交确认": "待确认", "提交鉴定单": "已确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    def _create_entry(self, values: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if not str(values.get(field) or "").strip()
        ]
        if missing:
            return None, missing
        # 验证指派日期不是未来
        assign_date = str(values.get("指派日期", "")).strip()
        if assign_date:
            try:
                ad = datetime.strptime(assign_date, "%Y-%m-%d")
                if ad > datetime.now():
                    return None, [f"指派日期 {assign_date} 不能晚于今天"]
            except ValueError:
                pass
        rows = store.rows(self.MODULE)
        entry = {"id": max((int(row.get("id", 0)) for row in rows), default=0) + 1}
        entry.update({field: values.get(field) for field in self.LIST_FIELDS})
        entry["status"] = self.STATUS_ORDER[0]
        entry["pending"] = True
        entry["abnormal"] = False
        rows.append(entry)
        return entry, []

    def submit_conclusion(
        self, entry_id: int, values: dict[str, Any]
    ) -> tuple[dict[str, Any] | None, str]:
        """专家提交/补证后填写鉴定结论。

        与通用动作不同：这里写入新的鉴定结论文本，并把“待补证”标记闭合；
        提交后单据进入「待确认」，仍需协调员执行「提交鉴定单」才成为已确认结论。
        未填实质结论时拒绝写入，避免空白/占位结论被当作已提交。
        """
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            conclusion = str(values.get("鉴定结论", "") or "").strip()
            if not conclusion:
                return None, "鉴定结论为空，不能提交；请填写实质鉴定结论"
            if conclusion in {"待鉴定", "待定", "待补证", "待补充", "暂无", "暂无结论"}:
                return None, f"鉴定结论仍为占位值「{conclusion}」，请填写实质结论后再提交"
            entry["鉴定结论"] = conclusion
            entry["结论提交时间"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            if str(values.get("完成日期", "") or "").strip():
                entry["完成日期"] = str(values["完成日期"]).strip()
            if values.get("补证完成") is not None:
                entry["补证完成"] = bool(values.get("补证完成"))
            else:
                # 提交了实质结论即视为补证事项已闭环（是否最终确认仍走状态流转）。
                if entry.get("补证清单"):
                    entry["补证完成"] = True
            if str(values.get("依据材料", "") or "").strip():
                entry["依据材料"] = str(values["依据材料"]).strip()
            # 专家提交结论后回到待确认，等待协调员确认；已撤回的单据不允许复活。
            if entry.get("status") != "已撤回":
                entry["status"] = "待确认"
                entry["pending"] = True
            return entry, f"鉴定单 {entry_id} 的结论已提交，等待协调员确认"