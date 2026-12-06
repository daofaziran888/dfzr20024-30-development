# 古籍数字化修复管理平台

图书馆登记古籍、管理修复工序与扫描批次，追踪每册从入库到数字化的全流程。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 古籍登记 | `book` | 古籍 | 书名、著者、版本年代 |
| 修复工序 | `restore` | 修复单 | 古籍编号、损坏描述、修复方案 |
| 纸页检测 | `paper_test` | 检测记录 | 古籍编号、页号、纤维成分 |
| 扫描批次 | `scan_batch` | 扫描批 | 古籍编号、扫描页数、分辨率 |
| 版本比对 | `version_diff` | 比对记录 | 古籍编号、对照版本、异文条数 |
| 库房管理 | `storage` | 库房位置 | 库房编号、架号、层号 |
| 调阅记录 | `lend` | 调阅单 | 古籍编号、调阅人、调阅目的 |
| 专家鉴定 | `expert` | 鉴定单 | 古籍编号、鉴定领域、指派专家 |
| 损坏报告 | `damage` | 损坏记录 | 古籍编号、损坏类型、发现日期 |
| 数字发布 | `publish` | 数字版本 | 古籍编号、文件大小、开放范围 |
| 编目扩展 | `catalog` | 编目条目 | 古籍编号、分类号、主题词 |
| 读者反馈 | `feedback` | 反馈记录 | 古籍编号、反馈内容、反馈人 |
| 经费项目 | `grant` | 项目档案 | 项目名称、经费来源、金额 |
| 展览策划 | `exhibit` | 展览活动 | 展览主题、展品数量、开展日期 |
| 保险登记 | `insurance` | 保险单 | 古籍编号、保险公司、保额 |
| 释读记录 | `transcript` | 释读稿 | 古籍编号、原文段落、释读结果 |
| 温湿度监控 | `temp_monitor` | 环境数据 | 库房编号、记录时间、温度 |
| 缩微拍摄 | `microfilm` | 缩微胶卷 | 古籍编号、胶卷编号、拍摄帧数 |
| 装帧修复 | `bind_repair` | 装帧记录 | 古籍编号、装帧类型、修复材料 |
| 应急方案 | `emergency` | 应急记录 | 方案名称、适用场景、演练日期 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 鉴定依据核对与鉴定采用单

专家鉴定单可以登记指派但尚未形成结论；数字发布前必须先做**鉴定依据核对**，区分
「已有确认结论」与「待证」，核对通过后取得一份**鉴定采用单**，数字发布页凭采用单
确定实际公开的版本说明。工作台入口：左侧导航「鉴定依据核对」（路由 `/appraisal-review`，
专家鉴定、数字发布页右上角也有跳转按钮）。

核心规则（由 `backend/app/services/appraisal_review.py` 与
`backend/app/routers/appraisal.py` 实现）：

- 只有 `status=已确认` 且鉴定结论非空、非占位值（`待鉴定/待补证/待定` 等）的鉴定单
  才能核对通过并取得采用单；草稿、未指派专家、空白/占位结论、待补证、已提交待确认、
  依据读取失败分别返回稳定 `code` 与可读原因、业务待办，页面以「待证空态」说明原因。
- 鉴定采用单冻结当时的结论快照（含 SHA-256 指纹）；同一发布申请对同一鉴定单的重试
  幂等，只产生一份采用单；鉴定单与发布申请不属于同一册时拒绝采用，禁止把另一册结论
  作为甲册依据。
- 数字版本申请按组件拆分公开范围：已确认扫描批次支撑的正文图像、凭材质采用单冻结
  结论生成的材质说明可公开；待证年代只显示待证原因与可继续办理的补充说明/待办，
  或登记「整轮等待」事项。
- 补证到达与刊行确认冲突时，可「先行刊行已核实部分」（幂等，不重复公开），或
  「整轮等待」；刊行记录带采用单与鉴定单回查锚点，可按实际采用单回查原结论。
- 年代鉴定后续确认完成后，编辑只能另发**补充公开说明**（新采用单），不改写原刊行
  版本的依据；未确认结论发起补充公开会被硬拦截。

甲册演示数据（馆藏编号 `BK-JIA-01`）随种子提供：材质鉴定单 `#3` 已确认可采用，
版本年代鉴定单 `#4` 初始待补证，发布申请 `PUBAPP-JIA-01` 含正文图像/材质说明/待证年代；
核对页右上角「重置甲册演示」或 `POST /api/appraisal/reset-demo` 可反复演练。
另有 `#6` 读取失败、`#7` 真实待确认、`#2/#8` 结论仍空/草稿未指派等情形样例。

主要接口：

| 方法与路径 | 作用 |
| --- | --- |
| `GET /api/appraisal/scenario` | 甲册剧情与三类待办情形一站式数据 |
| `GET /api/appraisal/orders` | 鉴定单列表（含核对 code、原因、待办） |
| `GET /api/appraisal/orders/{id}/verify?retry=` | 核对鉴定依据、依据清单与分类 |
| `POST /api/appraisal/orders/{id}/conclusion` | 专家提交/补证后的实质结论 |
| `POST /api/appraisal/adoptions` | 核对通过并取得鉴定采用单（幂等、禁跨册） |
| `GET /api/appraisal/adoptions` / `/{采用单号}` | 采用单清单与冻结快照 |
| `POST /api/publish-applications` | 登记含三类组件的数字版本申请 |
| `GET /api/publish-applications/{申请号}` | 发布页视图：范围、版本说明、冲突、待办 |
| `POST /api/publish-applications/{申请号}/decide` | `publish_verified` 先行刊行 / `wait_round` 整轮等待 |
| `POST /api/publish-applications/{申请号}/supplement` | 依据已完成年代鉴定发起补充公开说明 |
| `GET /api/publications/{发布模块id}/trace` | 按实际采用单回查原结论与后续补充 |
| `POST /api/appraisal/supplements` | 补充公开说明（资源式别名 `/api/appraisal_adoption`、`/api/adoptions`、`/api/publish_applications` 同样可用） |

验收测试：`backend/tests/test_appraisal_adoption.py` 完整复刻甲册剧情与全部幂等、
跨册、未确认拦截、快照不变量；在 `backend` 目录执行
`.venv/bin/python -m pytest tests/ -q` 可运行全部 27 项测试。
