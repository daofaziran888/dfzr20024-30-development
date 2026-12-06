"""鉴定依据核对 / 鉴定采用单 / 数字发布范围与补充公开说明的业务验收测试。

完整复刻甲册剧情：
甲册材质鉴定已确认、版本年代鉴定待补证；编辑提交含正文图像、材质说明、待证年代的
数字版本申请并同意公开可独立核实部分；随后年代鉴定提交，补证与刊行冲突；
最终先行刊行已核实范围，年代鉴定确认后另发补充公开说明。
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

JIA_APP = "PUBAPP-JIA-01"
JIA_BOOK = "BK-JIA-01"
MAT_ORDER = 3   # 甲册材质鉴定（已确认）
ERA_ORDER = 4   # 甲册版本年代鉴定（初始待补证）
YI_ORDER = 5    # 乙册已确认年代鉴定（跨册陷阱）
READ_FAIL_ORDER = 6
PENDING_ORDER = 7
DRAFT_ORDER = 8

ERA_CONCLUSION = "甲册版本年代经牌记、避讳字与刻工比对，确认为南宋绍兴二年（1132）刻本。"


def post(path: str, body: dict):
    resp = client.post(path, json=body)
    assert resp.status_code == 200, resp.text
    return resp.json()


def get(path: str):
    resp = client.get(path)
    assert resp.status_code == 200, resp.text
    return resp.json()


def test_health_and_overview_still_count_20_modules():
    """新增核对集合不改变 20 个业务模块的计数契约。"""
    health = get("/api/health")
    assert health["modules"] == 20
    overview = get("/api/overview")
    assert len(overview["modules"]) == 20
    assert {m["name"] for m in overview["modules"]} == {
        "book", "restore", "paper_test", "scan_batch", "version_diff", "storage",
        "lend", "expert", "damage", "publish", "catalog", "feedback", "grant",
        "exhibit", "insurance", "transcript", "temp_monitor", "microfilm",
        "bind_repair", "emergency",
    }


def test_scenario_seed_matches_jia_story():
    """种子数据即甲册剧情起点：材质已确认、年代待补证，申请含三类组件。"""
    scenario = get("/api/appraisal/scenario")
    jia = scenario["甲册"]
    assert jia["古籍编号"] == JIA_BOOK
    assert jia["材质鉴定单"]["id"] == MAT_ORDER
    assert jia["材质鉴定单"]["核对代码"] == "confirmed"
    assert jia["材质鉴定单"]["可采用"] is True
    assert jia["年代鉴定单"]["核对代码"] == "awaiting_supplement"
    assert jia["年代鉴定单"]["待证"] is True
    app_view = jia["发布申请"]
    assert app_view["申请号"] == JIA_APP
    assert set(app_view["内容组件"].keys()) >= {"正文图像", "材质说明", "待证年代"}
    assert app_view["同意公开可独立核实部分"] is True
    assert app_view["scope"]["正文图像"]["可公开"] is True
    assert app_view["scope"]["材质说明"]["可公开"] is False
    assert app_view["scope"]["材质说明"]["待办"]["kind"] == "adopt_basis"
    assert app_view["scope"]["待证年代"]["可公开"] is False
    assert app_view["conflict"]["冲突"] is False


def test_verify_distinguishes_read_failed_blank_and_pending():
    """发布办理遇到的三类情形必须有不同 code、原因与待办。"""
    failed = get(f"/api/appraisal/orders/{READ_FAIL_ORDER}/verify")["verification"]
    assert failed["code"] == "read_failed"
    assert failed["adoptable"] is False
    assert failed["todo"]["kind"] == "retry_read"
    assert "读取失败" in failed["reason"]
    # 重试读取返回同一分类且记录尝试次数
    retried = get(f"/api/appraisal/orders/{READ_FAIL_ORDER}/verify?retry=true")["verification"]
    assert retried["code"] == "read_failed"
    assert retried["retry_attempts"] >= 1

    blank = get(f"/api/appraisal/orders/2/verify")["verification"]
    assert blank["code"] == "blank_conclusion"
    assert blank["proof_state"] == "待证"
    assert blank["todo"]["kind"] == "fill_conclusion"

    draft = get(f"/api/appraisal/orders/{DRAFT_ORDER}/verify")["verification"]
    assert draft["code"] in ("unassigned", "draft")
    assert draft["adoptable"] is False
    assert "未指派" in draft["reason"] or "草稿" in draft["reason"]

    pending = get(f"/api/appraisal/orders/{PENDING_ORDER}/verify")["verification"]
    assert pending["code"] == "pending_confirmation"
    assert pending["todo"]["kind"] == "confirm_appraisal"
    assert "尚未经协调员确认" in pending["reason"]

    confirmed = get(f"/api/appraisal/orders/{MAT_ORDER}/verify")["verification"]
    assert confirmed["code"] == "confirmed"
    assert confirmed["adoptable"] is True
    assert any(item["项"] == "鉴定结论" and item["齐备"] for item in confirmed["basis_items"])

    # 故障注入钩子：健康单据也能被显式标记为读取失败，供前端区分处理。
    injected = post("/api/appraisal/verify", {"鉴定单id": MAT_ORDER, "模拟读取失败": True})["verification"]
    assert injected["code"] == "read_failed"


def test_adopt_rejects_pending_and_cross_volume_and_is_idempotent():
    """待证/跨册不得取得采用单；同一申请同一鉴定单重试只有一份采用单。"""
    # 年代单仍待补证：核对不通过，不能取得采用单
    blocked = post("/api/appraisal/adoptions", {"鉴定单id": ERA_ORDER, "发布申请号": JIA_APP})
    assert blocked["ok"] is False
    assert blocked["verification"]["code"] == "awaiting_supplement"
    assert "待补证" in blocked["message"]

    # 正式核对材质单并取得采用单
    adopted = post("/api/appraisal/adoptions", {
        "鉴定单id": MAT_ORDER, "发布申请号": JIA_APP, "核对人": "李芳",
    })
    assert adopted["ok"] is True, adopted
    adoption = adopted["adoption"]
    assert adoption["采用单号"].startswith("ADOPT-")
    assert adoption["鉴定单id"] == MAT_ORDER
    assert adoption["发布申请号"] == JIA_APP
    assert adoption["适用组件"] == "material"
    assert adoption["采用结论快照"]["鉴定结论"] == get(f"/api/expert/{MAT_ORDER}")["鉴定结论"]
    assert len(adoption["采用结论快照"]["结论指纹"]) == 16
    assert "材质说明" in adoption["公开版本说明"]

    first_no = adoption["采用单号"]
    # 断线重试：同样的请求再次提交，返回同一份采用单
    retry = post("/api/appraisal/adoptions", {
        "鉴定单id": MAT_ORDER, "发布申请号": JIA_APP, "核对人": "李芳",
    })
    assert retry["ok"] is True
    assert retry["reused"] is True
    assert retry["adoption"]["采用单号"] == first_no

    app_view = get(f"/api/publish-applications/{JIA_APP}")
    material_scope = app_view["scope"]["材质说明"]
    assert material_scope["可公开"] is True
    assert material_scope["依据采用单号"] == first_no
    assert first_no in [a["采用单号"] for a in app_view["adoptions"]]
    assert adoption["公开版本说明"] in app_view["实际公开版本说明"]
    assert adoption["采用结论快照"]["鉴定结论"] in app_view["实际公开版本说明"]

    # 跨册拦截：乙册已确认年代结论不能作为甲册依据
    cross = post("/api/appraisal/adoptions", {"鉴定单id": YI_ORDER, "发布申请号": JIA_APP})
    assert cross["ok"] is False
    assert "跨册采用被拦截" in cross["message"]
    assert "BK-YI-01" in cross["message"] and JIA_BOOK in cross["message"]

    # 显式传入错误目标册同样拦截
    mismatch = post("/api/appraisal/adoptions", {
        "鉴定单id": MAT_ORDER, "发布申请号": JIA_APP, "古籍编号": "BK-YI-01",
    })
    assert mismatch["ok"] is False
    assert "不一致" in mismatch["message"]

    # 该申请下材质采用单只有一份
    adoptions = get("/api/appraisal/adoptions")["items"]
    jia_mat = [a for a in adoptions if a["发布申请号"] == JIA_APP and a["鉴定单id"] == MAT_ORDER]
    assert len(jia_mat) == 1


def test_jia_conflict_publication_trace_and_supplement():
    """年代提交→冲突→先行刊行→幂等→回查原依据→确认后补充公开说明。"""
    # 前置：确保材质采用单已存在（与上一测试同会话共享库；若单独运行则先办理）
    app_view = get(f"/api/publish-applications/{JIA_APP}")
    mat_adoptions = [a for a in app_view["adoptions"] if a["适用组件"] == "material"]
    if not mat_adoptions:
        adopted = post("/api/appraisal/adoptions", {
            "鉴定单id": MAT_ORDER, "发布申请号": JIA_APP, "核对人": "李芳",
        })
        assert adopted["ok"] is True
        mat_no = adopted["adoption"]["采用单号"]
    else:
        mat_no = mat_adoptions[-1]["采用单号"]

    original_material_conclusion = get(f"/api/expert/{MAT_ORDER}")["鉴定结论"]

    # 年代鉴定提交实质结论（补证闭环），单据进入待确认 —— 补证与刊行冲突
    submitted = post(f"/api/appraisal/orders/{ERA_ORDER}/conclusion", {
        "鉴定结论": ERA_CONCLUSION, "补证完成": True,
    })
    assert submitted["ok"] is True, submitted
    assert submitted["entry"]["status"] == "待确认"

    app_view = get(f"/api/publish-applications/{JIA_APP}")
    assert app_view["conflict"]["冲突"] is True
    assert app_view["conflict"]["类型"] == "补证到达与刊行确认冲突"
    era_scope = app_view["scope"]["待证年代"]
    assert era_scope["可公开"] is False
    assert era_scope["状态"] == "结论已提交，待确认"
    assert any(t["kind"] == "resolve_conflict" for t in app_view["todos"])

    # 冲突未处理前，用未确认的年代单发起补充公开说明必须被拦截
    early_sup = post(f"/api/publish-applications/{JIA_APP}/supplement", {"鉴定单id": ERA_ORDER})
    assert early_sup["ok"] is False
    assert "未确认结论不得成为公开结论" in early_sup["message"]

    # 编辑选择：先行刊行已核实的图像与材质说明，年代保留待证
    decided = post(f"/api/publish-applications/{JIA_APP}/decide", {
        "决策": "publish_verified", "操作人": "李芳",
    })
    assert decided["ok"] is True, decided
    publication = decided["publication"]
    pub_no = publication["发布记录号"]
    publish_id = publication["发布模块id"]
    assert publication["采用单号列表"] == [mat_no]
    assert publication["待证事项快照"] and publication["待证事项快照"][0]["组件"] == "版本年代"
    assert "材质说明" in publication["实际公开版本说明"]
    assert ERA_CONCLUSION not in publication["实际公开版本说明"]

    # 通用数字发布列表中可见该发布记录，且带采用单回查锚点
    publish_rows = get("/api/publish?size=200")["items"]
    pub_row = next(r for r in publish_rows if r["id"] == publish_id)
    assert pub_row["status"] == "已确认"
    assert pub_row["发布申请号"] == JIA_APP
    assert pub_row["鉴定采用单号"] == mat_no
    assert "正文图像" in pub_row["开放范围"] and "材质说明" in pub_row["开放范围"]
    assert "待证" in pub_row["开放范围"]
    assert original_material_conclusion in pub_row["版本说明"]
    assert ERA_CONCLUSION not in pub_row["版本说明"]  # 未确认年代不得进入原版本说明

    # 断线重试刊行决策：幂等返回同一发布记录，不重复公开
    retry_decide = post(f"/api/publish-applications/{JIA_APP}/decide", {
        "决策": "publish_verified", "操作人": "李芳",
    })
    assert retry_decide["ok"] is True
    assert retry_decide["publication"]["发布记录号"] == pub_no
    pubs = get("/api/publications")["items"]
    assert [p for p in pubs if p["申请号"] == JIA_APP] == [p for p in pubs if p["申请号"] == JIA_APP and p["发布记录号"] == pub_no]
    assert len([p for p in pubs if p["申请号"] == JIA_APP]) == 1
    assert len([r for r in publish_rows if r.get("发布申请号") == JIA_APP]) == 1

    # 回查：按实际采用单回查原结论，快照与当前材质结论一致
    trace = get(f"/api/publications/{publish_id}/trace")
    assert trace["发布记录"]["id"] == publish_id
    assert len(trace["原依据回查"]) == 1
    basis = trace["原依据回查"][0]
    assert basis["采用单号"] == mat_no
    assert basis["鉴定单id"] == MAT_ORDER
    assert basis["冻结原结论"] == original_material_conclusion
    assert basis["原依据是否变化"] is False
    assert trace["实际公开范围"]["材质说明"]["可公开"] is True
    assert trace["实际公开范围"]["待证年代"]["可公开"] is False

    # 协调员确认年代鉴定单（通用状态流转）
    confirmed = post(f"/api/expert/{ERA_ORDER}/actions", {"action": "提交鉴定单"})
    assert confirmed["ok"] is True, confirmed
    assert confirmed["entry"]["status"] == "已确认"
    era_verify = get(f"/api/appraisal/orders/{ERA_ORDER}/verify")["verification"]
    assert era_verify["code"] == "confirmed"

    app_view = get(f"/api/publish-applications/{JIA_APP}")
    assert app_view["supplement_available"] is True

    # 依据已完成的年代鉴定发起补充公开说明
    supplement = post(f"/api/publish-applications/{JIA_APP}/supplement", {
        "鉴定单id": ERA_ORDER, "核对人": "李芳",
    })
    assert supplement["ok"] is True, supplement
    sup = supplement["supplement"]
    sup_no = sup["补充说明号"]
    era_adoption_no = sup["新采用单号"]
    assert era_adoption_no != mat_no
    assert sup["原发布记录号"] == pub_no
    assert ERA_CONCLUSION in sup["补充公开文本"]
    assert sup["冻结结论快照"]["鉴定结论"] == ERA_CONCLUSION

    # 补充重试幂等：只有一份补充说明与一份年代采用单
    sup_retry = post(f"/api/publish-applications/{JIA_APP}/supplement", {"鉴定单id": ERA_ORDER})
    assert sup_retry["ok"] is True
    assert sup_retry["reused"] is True
    assert sup_retry["supplement"]["补充说明号"] == sup_no
    supplements = get("/api/appraisal/supplements")["items"]
    assert len([s for s in supplements if s["原发布记录号"] == pub_no and s["依据鉴定单id"] == ERA_ORDER]) == 1

    # 回查包含后续补充，且原公开版本依据未被补充鉴定改写
    trace2 = get(f"/api/publications/{publish_id}/trace")
    assert len(trace2["后续补充公开说明"]) == 1
    assert trace2["后续补充公开说明"][0]["补充说明号"] == sup_no
    basis_after = trace2["原依据回查"]
    assert len(basis_after) == 1  # 原刊行仍只引用材质采用单
    assert basis_after[0]["采用单号"] == mat_no
    assert basis_after[0]["原依据是否变化"] is False
    pub_row_after = get(f"/api/publish/{publish_id}")
    assert ERA_CONCLUSION not in pub_row_after["版本说明"]
    assert pub_row_after["补充公开说明号"] == [sup_no]

    # 跨册补充拦截：乙册鉴定不能补充到甲册发布
    cross_sup = post("/api/appraisal/supplements", {
        "鉴定单id": YI_ORDER, "发布模块id": publish_id,
    })
    assert cross_sup["ok"] is False
    assert "跨册补充被拦截" in cross_sup["message"]


def test_wait_round_path_registers_whole_round_wait():
    """整轮等待路径：不刊行并登记可继续办理的等待事项；无采用单不能刊行。"""
    created = post("/api/publish-applications", {
        "古籍编号": JIA_BOOK, "申请号": "PUBAPP-WAIT-01", "编辑": "李芳",
        "正文图像": "甲册正文图像236页",
        "待证年代": "南宋刻本（待补证）",
        "同意公开可独立核实部分": True,
    })
    assert created["ok"] is True, created
    app_no = created["application"]["申请号"]

    waited = post(f"/api/publish-applications/{app_no}/decide", {
        "决策": "wait_round", "操作人": "李芳",
    })
    assert waited["ok"] is True, waited
    view = get(f"/api/publish-applications/{app_no}")
    assert view["状态"] == "整轮等待中"
    assert view["整轮等待事项"]["类型"] == "whole_round_wait"
    assert str(ERA_ORDER) in (view["整轮等待事项"]["等待对象"] or "")

    # 等待轮次没有任何采用单，直接刊行被拒绝
    bad = post(f"/api/publish-applications/{app_no}/decide", {"决策": "publish_verified"})
    assert bad["ok"] is False
    assert "鉴定采用单" in bad["message"]
    assert get("/api/publications")["items"] and all(p["申请号"] != app_no for p in get("/api/publications")["items"])


def test_create_application_validation_and_components():
    """申请登记校验：未知古籍拒绝；组件被规范化并进入范围计算。"""
    bad = post("/api/publish-applications", {"古籍编号": "BK-UNKNOWN", "正文图像": "x"})
    assert bad["ok"] is False
    assert "未找到" in bad["message"]

    ok = post("/api/publish-applications", {
        "古籍编号": JIA_BOOK, "申请号": "PUBAPP-API-02", "编辑": "王编辑",
        "内容组件": {
            "正文图像": {"说明": "全册图像", "页数": 236},
            "材质说明": "皮纸材质说明拟稿",
            "待证年代": "年代待补证",
        },
    })
    assert ok["ok"] is True, ok
    view = get("/api/publish-applications/PUBAPP-API-02")
    assert view["scope"]["正文图像"]["可公开"] is True
    assert view["scope"]["待证年代"]["可公开"] is False
    assert view["todos"], "待证组件必须产生可办理待办"


def test_reset_demo_restores_initial_scenario():
    """演示重置可把剧情恢复到起点（放在文件最后，便于反复验收）。"""
    reset = post("/api/appraisal/reset-demo", {})
    assert reset["ok"] is True
    scenario = get("/api/appraisal/scenario")
    app_view = scenario["甲册"]["发布申请"]
    assert app_view["申请号"] == JIA_APP
    assert app_view["状态"] == "已提交"
    assert app_view["adoptions"] == []
    assert scenario["甲册"]["刊行记录"] == []
    assert scenario["甲册"]["补充说明"] == []
    assert scenario["甲册"]["年代鉴定单"]["核对代码"] == "awaiting_supplement"
    # 20 模块契约在重置后依然成立
    assert get("/api/health")["modules"] == 20


def test_resource_style_alias_paths():
    """资源式别名与通用 {values} 报文同样可用（在重置用例之后运行，库为种子起点）。"""
    listing = client.get("/api/appraisal_adoption")
    assert listing.status_code == 200
    assert listing.json()["items"] == []

    created = client.post("/api/appraisal_adoption", json={
        "values": {"鉴定单id": MAT_ORDER, "发布申请号": JIA_APP, "核对人": "别名测试"},
    })
    assert created.status_code == 200
    data = created.json()
    assert data["ok"] is True, data
    adoption_no = data["adoption"]["采用单号"]

    by_id = client.get("/api/appraisal_adoption/1")
    assert by_id.status_code == 200
    assert by_id.json()["采用单号"] == adoption_no
    by_no = client.get(f"/api/adoptions/{adoption_no}")
    assert by_no.status_code == 200
    assert by_no.json()["采用单号"] == adoption_no
    assert client.get("/api/adoptions").json()["total"] == 1

    app_resp = client.post("/api/publish_applications", json={
        "values": {"古籍编号": JIA_BOOK, "申请号": "PUBAPP-ALIAS-1", "编辑": "别名测试员"},
    })
    app_data = app_resp.json()
    assert app_data["ok"] is True, app_data
    assert app_data["application"]["申请号"] == "PUBAPP-ALIAS-1"
    detail = client.get("/api/publish_applications/PUBAPP-ALIAS-1")
    assert detail.status_code == 200
    assert detail.json()["申请号"] == "PUBAPP-ALIAS-1"
