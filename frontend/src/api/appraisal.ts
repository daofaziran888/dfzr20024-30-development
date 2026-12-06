/** 鉴定依据核对域接口封装：核对分类、鉴定采用单、发布申请、刊行回查与补充公开。 */
import { fetchJson, request } from './client'

export type VerdictCode =
  | 'confirmed'
  | 'awaiting_supplement'
  | 'pending_confirmation'
  | 'blank_conclusion'
  | 'draft'
  | 'unassigned'
  | 'withdrawn'
  | 'read_failed'
  | 'not_found'

export type Todo = {
  kind: string
  title: string
  action: string
  owner?: string
  items?: string[]
}

export type BasisItem = { 项: string; 内容: string; 齐备: boolean }

export type Verification = {
  code: VerdictCode
  situation: string
  proof_state: string
  adoptable: boolean
  reason: string
  todo: Todo | null
  error_code?: string
  retryable?: boolean
  retry_attempts?: number
  supplement_items?: string[]
  book_name?: string
  order?: AppraisalOrder
  basis_items?: BasisItem[]
}

export type AppraisalOrder = {
  id: number
  status: string
  pending?: boolean
  abnormal?: boolean
  古籍编号: string
  鉴定领域: string
  指派专家: string
  指派日期: string
  鉴定结论: string
  完成日期: string
  协调员?: string
  核对状态?: string
  核对代码?: VerdictCode
  待证?: boolean
  可采用?: boolean
  核对原因?: string
  待办?: Todo | null
  补证清单?: string[]
  补证完成?: boolean
  结论提交时间?: string
  依据材料?: string
  依据读取状态?: string
  读取错误码?: string
  读取错误说明?: string
  读取尝试次数?: number
  [key: string]: unknown
}

export type AdoptionSnapshot = {
  鉴定单id: number
  status: string
  鉴定领域: string
  鉴定结论: string
  指派专家: string
  完成日期: string
  依据材料: string
  冻结时间: string
  结论指纹: string
}

export type Adoption = {
  id: number
  采用单号: string
  幂等键: string
  发布申请号: string
  用途: string
  古籍编号: string
  古籍名称: string
  鉴定单id: number
  鉴定领域: string
  指派专家: string
  适用组件: string
  适用组件名称: string
  核对人: string
  核对时间: string
  核对依据: BasisItem[]
  采用结论快照: AdoptionSnapshot
  公开版本说明: string
  状态: string
  备注: string
}

export type ScopeItem = {
  组件: string
  可公开: boolean
  公开范围?: string
  状态: string
  依据?: string[]
  依据采用单号?: string
  依据鉴定单id?: number
  冻结结论?: string
  待证原因?: string | null
  待办?: Todo | null
  关联鉴定单id?: number | null
  已完成可补充公开?: boolean
}

export type Conflict = {
  冲突?: boolean
  类型?: string
  说明?: string
  年代鉴定单id?: number
  年代核对?: Verification
  可选处理?: { 决策: string; 名称: string; 说明: string }[]
}

export type PendingItem = {
  组件: string
  范围键?: string
  原因?: string | null
  待办?: Todo | null
}

export type Publication = {
  id: number
  发布记录号: string
  申请号: string
  古籍编号: string
  书名: string
  刊行决策: string
  刊行人: string
  刊行时间: string
  采用单号列表: string[]
  依据鉴定单id列表: number[]
  实际公开版本说明: string
  公开范围快照: Record<string, ScopeItem>
  待证事项快照: PendingItem[]
  发布模块id?: number
}

export type WaitItem = {
  类型: string
  事项: string
  等待对象: string
  当前状态: string
  原因: string
  登记时间: string
  登记人: string
  说明?: string
}

export type PublishApplication = {
  id: number
  申请号: string
  古籍编号: string
  书名: string
  申请标题: string
  编辑: string
  提交时间: string
  状态: string
  文件大小?: string
  内容组件: Record<string, unknown>
  同意公开可独立核实部分: boolean
  备注?: string
  采用单号列表: string[]
  发布记录号?: string | null
  整轮等待事项?: WaitItem
}

export type ApplicationView = PublishApplication & {
  adoptions: Adoption[]
  实际公开版本说明: string
  scope: Record<string, ScopeItem>
  conflict: Conflict
  todos: Todo[]
  supplement_available: boolean
  publication: Publication | null
}

export type Supplement = {
  id: number
  补充说明号: string
  幂等键: string
  原发布记录号: string
  原发布模块id?: number
  原申请号: string
  古籍编号: string
  新采用单号: string
  依据鉴定单id: number
  鉴定领域: string
  补充公开文本: string
  冻结结论快照: AdoptionSnapshot
  发起人: string
  发起时间: string
  状态: string
}

export type BasisTrace = {
  采用单号: string
  鉴定单id: number
  鉴定领域: string
  冻结原结论: string
  冻结状态: string
  冻结时间: string
  结论指纹: string
  鉴定单当前状态: string
  当前结论: string
  当前结论指纹: string | null
  原依据是否变化: boolean
}

export type Trace = {
  发布记录: {
    id: number
    status?: string
    开放范围?: string
    版本说明?: string
    鉴定采用单号?: string
    补充公开说明号?: string[]
    [key: string]: unknown
  }
  刊行记录: Publication | null
  实际公开范围: Record<string, ScopeItem>
  原依据回查: BasisTrace[]
  后续补充公开说明: Supplement[]
}

export type Scenario = {
  甲册: {
    古籍编号: string
    book: Record<string, unknown> | null
    材质鉴定单: AppraisalOrder
    年代鉴定单: AppraisalOrder
    发布申请: ApplicationView
    采用单: Adoption[]
    刊行记录: Publication[]
    补充说明: Supplement[]
  }
  情形样例: Record<string, AppraisalOrder>
  全部鉴定单: AppraisalOrder[]
}

export type MutationResult<T> = { ok: boolean; message: string } & Partial<T>

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body ?? {}) })
  if (!response.ok) throw new Error(`接口返回 ${response.status}，操作未完成`)
  return (await response.json()) as T
}

export const appraisalApi = {
  scenario: () => fetchJson<Scenario>('/api/appraisal/scenario'),
  listApplications: () =>
    fetchJson<{ items: PublishApplication[]; total: number }>('/api/publish-applications'),
  getApplication: (appNo: string) =>
    fetchJson<ApplicationView>(`/api/publish-applications/${encodeURIComponent(appNo)}`),
  verify: (orderId: number, retry = false) =>
    fetchJson<{ ok: boolean; verification: Verification }>(
      `/api/appraisal/orders/${orderId}/verify${retry ? '?retry=true' : ''}`,
    ),
  submitConclusion: (
    orderId: number,
    body: { 鉴定结论: string; 补证完成?: boolean; 完成日期?: string },
  ) =>
    postJson<{ ok: boolean; message: string; entry: AppraisalOrder | null }>(
      `/api/appraisal/orders/${orderId}/conclusion`,
      body,
    ),
  expertAction: (orderId: number, action: string) =>
    postJson<{ ok: boolean; message: string; entry: AppraisalOrder | null }>(
      `/api/expert/${orderId}/actions`,
      { action },
    ),
  adopt: (body: {
    鉴定单id: number
    发布申请号?: string
    核对人?: string
    幂等键?: string
    备注?: string
  }) =>
    postJson<{
      ok: boolean
      message: string
      adoption: Adoption | null
      verification?: Verification
      reused?: boolean
    }>('/api/appraisal/adoptions', body),
  createApplication: (body: Record<string, unknown>) =>
    postJson<{ ok: boolean; message: string; application: PublishApplication | null }>(
      '/api/publish-applications',
      body,
    ),
  decide: (appNo: string, decision: string, operator = '李芳') =>
    postJson<{ ok: boolean; message: string; publication: Publication | null }>(
      `/api/publish-applications/${encodeURIComponent(appNo)}/decide`,
      { 决策: decision, 操作人: operator },
    ),
  supplementForApplication: (appNo: string, orderId: number, operator = '李芳') =>
    postJson<{
      ok: boolean
      message: string
      supplement: Supplement | null
      adoption: Adoption | null
      reused?: boolean
    }>(`/api/publish-applications/${encodeURIComponent(appNo)}/supplement`, {
      鉴定单id: orderId,
      核对人: operator,
    }),
  listAdoptions: () => fetchJson<{ items: Adoption[]; total: number }>('/api/appraisal/adoptions'),
  listPublications: () => fetchJson<{ items: Publication[]; total: number }>('/api/publications'),
  listSupplements: () =>
    fetchJson<{ items: Supplement[]; total: number }>('/api/appraisal/supplements'),
  trace: (publishId: number) => fetchJson<Trace>(`/api/publications/${publishId}/trace`),
  resetDemo: () =>
    postJson<{ ok: boolean; message: string }>('/api/appraisal/reset-demo', {}),
}

export function verdictBadge(code?: VerdictCode | string): { label: string; cls: string } {
  switch (code) {
    case 'confirmed':
      return { label: '已确认·可采用', cls: 'badge-ok' }
    case 'awaiting_supplement':
      return { label: '待补证', cls: 'badge-warn' }
    case 'pending_confirmation':
      return { label: '真实待确认', cls: 'badge-warn' }
    case 'blank_conclusion':
      return { label: '结论仍空·待证', cls: 'badge-danger' }
    case 'draft':
      return { label: '草稿·待证', cls: 'badge-muted' }
    case 'unassigned':
      return { label: '未指派·待证', cls: 'badge-danger' }
    case 'withdrawn':
      return { label: '已撤回', cls: 'badge-muted' }
    case 'read_failed':
      return { label: '读取失败', cls: 'badge-error' }
    default:
      return { label: code ? String(code) : '未核对', cls: 'badge-muted' }
  }
}
