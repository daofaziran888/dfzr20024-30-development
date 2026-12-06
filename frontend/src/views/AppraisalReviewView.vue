<template>
  <section class="page review-page" data-testid="review-page">
    <header class="page-head">
      <div>
        <h2>鉴定依据核对</h2>
        <p class="page-desc">
          编辑选择鉴定单核对鉴定依据，核对通过后取得鉴定采用单；数字发布凭采用单确定实际公开的版本说明，
          已确认且内容非空的结论才可公开，草稿、未指派与空白结论一律显示待证。
        </p>
      </div>
      <div class="page-actions">
        <button class="btn" data-testid="review-refresh" type="button" :disabled="loading" @click="refresh()">
          {{ loading ? '加载中…' : '刷新核对数据' }}
        </button>
        <button class="btn danger-ghost" data-testid="review-reset" type="button" :disabled="busyAction === 'reset'" @click="resetDemo">
          重置甲册演示
        </button>
      </div>
    </header>

    <p v-if="notice" class="notice" :class="notice.ok ? 'notice-ok' : 'notice-err'" role="status" data-testid="review-notice">
      <span>{{ notice.text }}</span>
      <button class="link" type="button" aria-label="关闭提示" @click="notice = null">×</button>
    </p>
    <p v-if="loadError" class="error-text" role="alert" data-testid="review-error">
      {{ loadError }} <button class="link" type="button" @click="refresh()">重试</button>
    </p>
    <p v-if="loading && !scenarioReady" class="state-line" role="status" data-testid="review-loading">正在读取鉴定依据与发布申请…</p>

    <!-- ============ 甲册剧情与发布办理 ============ -->
    <section class="review-panel" data-testid="jia-panel">
      <div class="panel-head">
        <div>
          <h3>甲册数字发布办理</h3>
          <p class="panel-sub">
            甲册·宋刻文集残卷（{{ JIA_BOOK }}）：材质鉴定已确认，版本年代鉴定待补证；
            申请同时包含正文图像、材质说明与待证年代，编辑同意公开可独立核实部分。
          </p>
        </div>
        <div class="panel-tools">
          <label class="app-select-wrap">
            <span>发布申请</span>
            <select v-model="selectedAppNo" data-testid="app-select" @change="loadApp">
              <option v-for="item in applications" :key="item.申请号" :value="item.申请号">
                {{ item.申请号 }}（{{ item.状态 }}）
              </option>
            </select>
          </label>
          <button class="btn primary" data-testid="open-create-app" type="button" @click="openCreateApp">
            登记数字版本申请
          </button>
        </div>
      </div>

      <ol class="stepper" data-testid="jia-stepper">
        <li v-for="step in steps" :key="step.label" class="step" :class="`step-${step.state}`" :data-testid="`step-${step.index}`">
          <span class="step-dot">{{ step.index + 1 }}</span>
          <div class="step-body">
            <strong>{{ step.label }}</strong>
            <small>{{ step.desc }}</small>
          </div>
        </li>
      </ol>

      <div v-if="appView" class="app-body">
        <!-- 冲突横幅 -->
        <div v-if="appView.conflict.冲突" class="conflict-banner" data-testid="conflict-banner">
          <div class="conflict-text">
            <strong>⚠ {{ appView.conflict.类型 }}</strong>
            <p>{{ appView.conflict.说明 }}</p>
          </div>
          <div class="conflict-actions">
            <button
              class="btn primary"
              data-testid="decide-publish"
              type="button"
              :disabled="busyAction === 'decide-publish_verified'"
              @click="decide('publish_verified')"
            >
              先行刊行已核实部分
            </button>
            <button
              class="btn"
              data-testid="decide-wait"
              type="button"
              :disabled="busyAction === 'decide-wait_round'"
              @click="decide('wait_round')"
            >
              整轮等待年代补证
            </button>
          </div>
        </div>

        <!-- 整轮等待事项 -->
        <div v-if="appView.整轮等待事项" class="wait-card" data-testid="wait-card">
          <strong>⏳ 整轮等待事项：{{ appView.整轮等待事项.事项 }}</strong>
          <p>
            等待对象：{{ appView.整轮等待事项.等待对象 }}；当前状态：{{ appView.整轮等待事项.当前状态 }}。
            原因：{{ appView.整轮等待事项.原因 }}
          </p>
          <button class="btn" data-testid="resume-publish" type="button" :disabled="busyAction === 'decide-publish_verified'" @click="decide('publish_verified')">
            等待结束，刊行当前已核实范围
          </button>
        </div>

        <!-- 已刊行卡片 -->
        <div v-if="appView.publication" class="publication-card" data-testid="publication-card">
          <div class="pub-main">
            <strong>✅ 已刊行：{{ appView.publication.发布记录号 }}</strong>
            <span class="muted">刊行人 {{ appView.publication.刊行人 }} · {{ appView.publication.刊行时间 }} · {{ appView.publication.刊行决策 }}</span>
            <span class="muted">依据采用单：{{ appView.publication.采用单号列表.join('、') }}</span>
          </div>
          <div class="pub-actions">
            <button class="btn" :data-testid="`trace-publish-${appView.publication.发布模块id}`" type="button" @click="openTrace(appView.publication!.发布模块id!)">
              按采用单回查原结论
            </button>
            <button
              v-if="appView.supplement_available"
              class="btn primary"
              data-testid="supplement-era-btn"
              type="button"
              :disabled="busyAction === 'supplement'"
              @click="doSupplement"
            >
              依据已完成年代鉴定发起补充公开说明
            </button>
            <span v-else-if="hasSupplementForApp" class="ok-text" data-testid="supplement-done">
              已发起补充公开说明（见下方清单与回查）
            </span>
          </div>
        </div>

        <!-- 分组件公开范围 -->
        <div class="scope-grid">
          <article
            v-for="(item, key) in appView.scope"
            :key="key"
            class="scope-card"
            :class="item.可公开 ? 'scope-open' : 'scope-pending'"
            :data-testid="`scope-${key}`"
          >
            <header>
              <h4>{{ item.组件 }}<span v-if="key !== item.组件" class="scope-key">（{{ key }}）</span></h4>
              <span class="badge" :class="item.可公开 ? 'badge-ok' : scopeBadgeClass(item, key)">
                {{ item.可公开 ? '可公开' : item.状态 }}
              </span>
            </header>
            <p class="scope-text">{{ item.公开范围 || '—' }}</p>
            <ul v-if="item.依据 && item.依据.length" class="basis-refs">
              <li v-for="ref in item.依据" :key="ref">{{ ref }}</li>
            </ul>
            <p v-if="item.依据采用单号" class="trace-ref">
              依据采用单 <button class="link" type="button" @click="openAdoptionByNo(item.依据采用单号!)">{{ item.依据采用单号 }}</button>
              （鉴定单 #{{ item.依据鉴定单id }}，结论已冻结）
            </p>
            <div v-if="!item.可公开" class="pending-reason" data-testid="pending-empty">
              <strong>待证原因：</strong>{{ item.待证原因 || '该组件尚无已确认结论。' }}
              <div v-if="item.待办" class="todo-line">
                <span class="todo-tag">业务待办</span>
                {{ item.待办.title }}：{{ item.待办.action }}
                <span v-if="item.待办.owner" class="muted">（责任人：{{ item.待办.owner }}）</span>
              </div>
              <div class="scope-actions">
                <button
                  v-if="key === '材质说明' && item.待办?.kind === 'adopt_basis' && item.关联鉴定单id"
                  class="btn primary small"
                  data-testid="verify-material-btn"
                  type="button"
                  @click="openVerifyById(item.关联鉴定单id!)"
                >
                  核对材质鉴定依据并取得采用单
                </button>
                <template v-if="scopeOrder(key)">
                  <button
                    v-if="scopeOrder(key)!.核对代码 === 'read_failed'"
                    class="btn small"
                    data-testid="scope-retry-read"
                    type="button"
                    @click="openVerify(scopeOrder(key)!)"
                  >
                    重试读取鉴定依据
                  </button>
                  <button
                    v-else-if="['awaiting_supplement', 'blank_conclusion', 'draft', 'unassigned'].includes(scopeOrder(key)!.核对代码 || '')"
                    class="btn small"
                    :data-testid="`scope-conclusion-${scopeOrder(key)!.id}`"
                    type="button"
                    @click="openConclusion(scopeOrder(key)!)"
                  >
                    提交/补录鉴定结论
                  </button>
                  <button
                    v-else-if="scopeOrder(key)!.核对代码 === 'pending_confirmation'"
                    class="btn small primary"
                    :data-testid="`scope-confirm-${scopeOrder(key)!.id}`"
                    type="button"
                    :disabled="busyAction === `confirm-${scopeOrder(key)!.id}`"
                    @click="confirmOrder(scopeOrder(key)!)"
                  >
                    协调员确认鉴定单
                  </button>
                  <button
                    v-else-if="scopeOrder(key)!.核对代码 === 'confirmed' && !appView.publication"
                    class="btn small primary"
                    type="button"
                    @click="openVerify(scopeOrder(key)!)"
                  >
                    核对并取得采用单
                  </button>
                </template>
              </div>
            </div>
          </article>
        </div>

        <!-- 实际公开版本说明 -->
        <div class="description-box" data-testid="public-description-box">
          <h4>数字发布页实际公开的版本说明（凭鉴定采用单确定）</h4>
          <div v-if="appView.实际公开版本说明" class="description-text" data-testid="public-description">
            {{ appView.实际公开版本说明 }}
          </div>
          <p v-else class="empty-state" data-testid="public-description-empty">
            尚无鉴定采用单：在对已确认且内容非空的鉴定单完成依据核对前，不能确定公开的版本说明；
            待证年代只会显示“待证”，不会成为公开结论。
          </p>
          <div v-if="appView.adoptions.length" class="adoption-chips">
            <button
              v-for="a in appView.adoptions"
              :key="a.采用单号"
              class="adoption-chip"
              type="button"
              @click="openAdoption(a)"
            >
              {{ a.采用单号 }} · {{ a.适用组件名称 }} · 鉴定单#{{ a.鉴定单id }}
            </button>
          </div>
        </div>

        <!-- 业务待办汇总 -->
        <div v-if="appView.todos.length" class="todo-panel" data-testid="todo-list">
          <h4>当前业务待办（区分处理）</h4>
          <ul>
            <li v-for="(todo, idx) in appView.todos" :key="idx">
              <span class="todo-kind">{{ todo.kind }}</span>
              <strong>{{ todo.title }}</strong> —— {{ todo.action }}
              <span v-if="todo.owner" class="muted">（{{ todo.owner }}）</span>
            </li>
          </ul>
        </div>
      </div>
    </section>

    <!-- ============ 全部鉴定单核对 ============ -->
    <section class="review-panel">
      <div class="panel-head">
        <div>
          <h3>鉴定单依据核对列表</h3>
          <p class="panel-sub">每张鉴定单按“状态 + 结论内容”给出核对情形；待证空态均说明原因与下一步待办。</p>
        </div>
      </div>
      <div class="table-scroll">
        <table class="data-table review-table">
          <thead>
            <tr>
              <th>鉴定单</th><th>古籍编号</th><th>鉴定领域</th><th>指派专家</th>
              <th>单据状态</th><th>核对情形</th><th>待证原因 / 业务待办</th><th>核对操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="order in orders" :key="order.id" :data-testid="`order-row-${order.id}`" :data-code="order.核对代码">
              <td>#{{ order.id }}</td>
              <td>{{ order.古籍编号 }}</td>
              <td>{{ order.鉴定领域 || '—' }}</td>
              <td>{{ order.指派专家 || '未指派' }}</td>
              <td>{{ order.status }}</td>
              <td>
                <span class="badge" :class="badge(order.核对代码).cls" :data-testid="`order-verdict-${order.id}`">
                  {{ order.核对状态 || badge(order.核对代码).label }}
                </span>
              </td>
              <td class="reason-cell">
                <div>{{ order.核对原因 }}</div>
                <div v-if="order.待办" class="muted todo-mini">待办：{{ order.待办.title }}（{{ order.待办.action }}）</div>
              </td>
              <td class="row-actions">
                <button class="link" :data-testid="`verify-order-${order.id}`" type="button" @click="openVerify(order)">核对依据</button>
                <button
                  v-if="['awaiting_supplement', 'blank_conclusion', 'draft', 'unassigned'].includes(order.核对代码 || '')"
                  class="link"
                  :data-testid="`conclusion-order-${order.id}`"
                  type="button"
                  @click="openConclusion(order)"
                >
                  提交结论
                </button>
                <button
                  v-if="order.核对代码 === 'pending_confirmation'"
                  class="link"
                  :data-testid="`confirm-order-${order.id}`"
                  type="button"
                  :disabled="busyAction === `confirm-${order.id}`"
                  @click="confirmOrder(order)"
                >
                  确认鉴定单
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- ============ 采用单 / 刊行 / 补充回查 ============ -->
    <section class="review-panel registry-grid">
      <div class="registry-col">
        <h3>鉴定采用单（{{ adoptions.length }}）</h3>
        <div class="table-scroll">
          <table class="data-table compact">
            <thead><tr><th>采用单号</th><th>发布申请</th><th>鉴定单</th><th>组件</th><th>核对人/时间</th><th>操作</th></tr></thead>
            <tbody>
              <tr v-for="a in adoptions" :key="a.采用单号" :data-testid="`adoption-row-${a.采用单号}`">
                <td><button class="link" type="button" @click="openAdoption(a)">{{ a.采用单号 }}</button></td>
                <td>{{ a.发布申请号 }}</td>
                <td>#{{ a.鉴定单id }}<br /><small class="muted">{{ a.鉴定领域 }}</small></td>
                <td>{{ a.适用组件名称 }}</td>
                <td>{{ a.核对人 }}<br /><small class="muted">{{ a.核对时间 }}</small></td>
                <td><button class="link" type="button" @click="openAdoption(a)">冻结快照</button></td>
              </tr>
              <tr v-if="!adoptions.length"><td colspan="6" class="empty-state">尚无鉴定采用单</td></tr>
            </tbody>
          </table>
        </div>
      </div>

      <div class="registry-col">
        <h3>刊行记录（{{ publications.length }}）</h3>
        <div class="table-scroll">
          <table class="data-table compact">
            <thead><tr><th>发布记录号</th><th>申请</th><th>册</th><th>采用单</th><th>回查</th></tr></thead>
            <tbody>
              <tr v-for="p in publications" :key="p.发布记录号" :data-testid="`publication-row-${p.发布模块id}`">
                <td>{{ p.发布记录号 }}</td>
                <td>{{ p.申请号 }}</td>
                <td>{{ p.古籍编号 }}</td>
                <td>{{ p.采用单号列表.join('、') }}</td>
                <td>
                  <button class="link" :data-testid="`trace-btn-${p.发布模块id}`" type="button" @click="openTrace(p.发布模块id!)">
                    回查原结论
                  </button>
                </td>
              </tr>
              <tr v-if="!publications.length"><td colspan="5" class="empty-state">尚无刊行记录</td></tr>
            </tbody>
          </table>
        </div>

        <h3 class="sup-head">补充公开说明（{{ supplements.length }}）</h3>
        <div class="table-scroll">
          <table class="data-table compact">
            <thead><tr><th>补充号</th><th>原刊行</th><th>新采用单/鉴定单</th><th>文本</th></tr></thead>
            <tbody>
              <tr v-for="s in supplements" :key="s.补充说明号" :data-testid="`supplement-row-${s.补充说明号}`">
                <td>{{ s.补充说明号 }}</td>
                <td>{{ s.原发布记录号 }}</td>
                <td>{{ s.新采用单号 }}<br /><small class="muted">鉴定单 #{{ s.依据鉴定单id }} · {{ s.鉴定领域 }}</small></td>
                <td class="reason-cell">{{ s.补充公开文本 }}</td>
              </tr>
              <tr v-if="!supplements.length"><td colspan="4" class="empty-state">尚无补充公开说明</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- ============ 核对依据弹窗 ============ -->
    <div v-if="verifyState" class="modal-backdrop" data-testid="verify-modal" @click.self="closeVerify">
      <div class="modal modal-wide">
        <h3>鉴定依据核对 · 鉴定单 #{{ verifyState.order.id }}</h3>
        <div class="modal-meta">
          <span>{{ verifyState.order.古籍编号 }} · {{ verifyState.order.鉴定领域 }}</span>
          <span class="badge" :class="badge(verifyState.verification?.code || verifyState.order.核对代码).cls">
            {{ verifyState.verification?.situation || verifyState.order.核对状态 }}
          </span>
        </div>

        <p v-if="verifyState.loading" class="state-line">正在读取鉴定依据…</p>
        <p v-else-if="verifyState.error && !verifyState.verification" class="error-text">{{ verifyState.error }}</p>

        <template v-if="verifyState.verification">
          <p class="verify-reason" :class="verifyState.verification.adoptable ? 'reason-ok' : 'reason-pending'">
            {{ verifyState.verification.reason }}
          </p>

          <div v-if="!verifyState.verification.adoptable" class="pending-empty-modal" data-testid="verify-pending-empty">
            <strong>待证空态：</strong>该鉴定单尚不能作为已鉴定通过的依据。
            <div v-if="verifyState.verification.todo" class="todo-line">
              <span class="todo-tag">待办</span>
              {{ verifyState.verification.todo.title }} —— {{ verifyState.verification.todo.action }}
              <span v-if="verifyState.verification.todo.owner" class="muted">（{{ verifyState.verification.todo.owner }}）</span>
            </div>
            <button
              v-if="verifyState.verification.code === 'read_failed'"
              class="btn"
              data-testid="verify-retry-read"
              type="button"
              :disabled="verifyState.loading"
              @click="retryVerify"
            >
              重试读取（已尝试 {{ verifyState.verification.retry_attempts || 0 }} 次）
            </button>
          </div>

          <h4>核对依据清单</h4>
          <table class="data-table compact basis-table">
            <thead><tr><th>依据项</th><th>内容</th><th>齐备</th></tr></thead>
            <tbody>
              <tr v-for="item in verifyState.verification.basis_items || []" :key="item.项">
                <td>{{ item.项 }}</td>
                <td>{{ item.内容 }}</td>
                <td>
                  <span class="badge" :class="item.齐备 ? 'badge-ok' : 'badge-danger'">{{ item.齐备 ? '齐备' : '缺失' }}</span>
                </td>
              </tr>
            </tbody>
          </table>

          <div v-if="verifyState.verification.adoptable" class="adopt-form">
            <h4>核对通过，取得鉴定采用单</h4>
            <label class="create-field">
              <span>绑定的发布采用申请号（断线重试按“申请+鉴定单”幂等）</span>
              <input v-model="verifyState.appNo" data-testid="adopt-app-no" placeholder="PUBAPP-JIA-01" />
            </label>
            <label class="create-field">
              <span>核对人</span>
              <input v-model="verifyState.operator" data-testid="adopt-operator" />
            </label>
            <p v-if="verifyState.error" class="error-text" data-testid="adopt-error">{{ verifyState.error }}</p>
            <div class="page-actions">
              <button class="btn" type="button" @click="closeVerify">关闭</button>
              <button class="btn primary" data-testid="adopt-submit" type="button" :disabled="verifyState.busy" @click="submitAdoption">
                {{ verifyState.busy ? '办理中…' : '核对无误，取得鉴定采用单' }}
              </button>
            </div>
          </div>

          <div v-if="verifyState.issued" class="issued-card" data-testid="adoption-issued">
            <strong>已取得鉴定采用单 {{ verifyState.issued.采用单号 }}</strong>
            <p>冻结结论：{{ verifyState.issued.采用结论快照.鉴定结论 }}</p>
            <p class="muted">结论指纹 {{ verifyState.issued.采用结论快照.结论指纹 }} · 冻结于 {{ verifyState.issued.采用结论快照.冻结时间 }}</p>
            <p>公开版本说明：{{ verifyState.issued.公开版本说明 }}</p>
            <div class="page-actions">
              <button class="btn primary" type="button" @click="closeVerify">完成</button>
            </div>
          </div>
        </template>
      </div>
    </div>

    <!-- ============ 提交鉴定结论弹窗 ============ -->
    <div v-if="conclusionState" class="modal-backdrop" data-testid="conclusion-modal" @click.self="conclusionState = null">
      <form class="modal" @submit.prevent="submitConclusion">
        <h3>提交鉴定结论 · 鉴定单 #{{ conclusionState.order.id }}（{{ conclusionState.order.鉴定领域 }}）</h3>
        <p class="muted">当前单据状态：{{ conclusionState.order.status }}；专家提交实质结论后进入「待确认」，协调员确认后才成为已确认结论。</p>
        <p v-if="conclusionState.order.鉴定结论" class="verify-reason reason-pending">原内容：{{ conclusionState.order.鉴定结论 }}</p>
        <label class="create-field">
          <span>实质鉴定结论（不能为空或占位值）</span>
          <textarea
            v-model="conclusionState.text"
            data-testid="conclusion-text"
            rows="5"
            placeholder="例如：经牌记、避讳字与刻工比对，确认为南宋绍兴二年（1132）刻本。"
          ></textarea>
        </label>
        <p v-if="conclusionState.error" class="error-text">{{ conclusionState.error }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="conclusionState = null">取消</button>
          <button class="btn primary" data-testid="conclusion-submit" type="submit" :disabled="conclusionState.busy">
            {{ conclusionState.busy ? '提交中…' : '提交结论（补证闭环）' }}
          </button>
        </div>
      </form>
    </div>

    <!-- ============ 采用单快照弹窗 ============ -->
    <div v-if="adoptionState" class="modal-backdrop" data-testid="adoption-modal" @click.self="adoptionState = null">
      <div class="modal modal-wide">
        <h3>鉴定采用单 {{ adoptionState.采用单号 }}</h3>
        <dl class="detail-dl">
          <dt>发布申请</dt><dd>{{ adoptionState.发布申请号 }}（{{ adoptionState.用途 }}）</dd>
          <dt>古籍</dt><dd>{{ adoptionState.古籍编号 }} {{ adoptionState.古籍名称 }}</dd>
          <dt>实际采用鉴定单</dt><dd>#{{ adoptionState.鉴定单id }} · {{ adoptionState.鉴定领域 }} · {{ adoptionState.指派专家 }}</dd>
          <dt>核对人/时间</dt><dd>{{ adoptionState.核对人 }} / {{ adoptionState.核对时间 }}</dd>
          <dt>冻结原结论</dt><dd class="quote">{{ adoptionState.采用结论快照.鉴定结论 }}</dd>
          <dt>冻结时状态</dt><dd>{{ adoptionState.采用结论快照.status }} · 完成日期 {{ adoptionState.采用结论快照.完成日期 || '未填' }}</dd>
          <dt>结论指纹</dt><dd class="mono">{{ adoptionState.采用结论快照.结论指纹 }}（冻结于 {{ adoptionState.采用结论快照.冻结时间 }}）</dd>
          <dt>公开版本说明</dt><dd class="quote">{{ adoptionState.公开版本说明 }}</dd>
        </dl>
        <div class="page-actions">
          <button class="btn primary" type="button" @click="adoptionState = null">关闭</button>
        </div>
      </div>
    </div>

    <!-- ============ 刊行回查弹窗 ============ -->
    <div v-if="traceState" class="modal-backdrop" data-testid="trace-modal" @click.self="traceState = null">
      <div class="modal modal-wide">
        <h3>刊行依据回查 · 发布记录 #{{ traceState.发布记录.id }}</h3>
        <p class="muted">开放范围：{{ traceState.发布记录.开放范围 || '—' }}</p>
        <h4>原依据回查（按实际采用的鉴定单）</h4>
        <div v-for="basis in traceState.原依据回查" :key="basis.采用单号" class="trace-basis">
          <div class="trace-basis-head">
            <strong>{{ basis.采用单号 }} · 鉴定单 #{{ basis.鉴定单id }}（{{ basis.鉴定领域 }}）</strong>
            <span class="badge" :class="basis.原依据是否变化 ? 'badge-error' : 'badge-ok'">
              {{ basis.原依据是否变化 ? '原依据已变化' : '冻结快照与原结论一致' }}
            </span>
          </div>
          <p class="quote">冻结原结论：{{ basis.冻结原结论 }}</p>
          <p class="muted">
            冻结状态 {{ basis.冻结状态 }} / {{ basis.冻结时间 }}；指纹 {{ basis.结论指纹 }}；
            鉴定单当前状态：{{ basis.鉴定单当前状态 }}
          </p>
        </div>
        <p v-if="!traceState.原依据回查.length" class="empty-state">该发布记录没有关联的鉴定采用单。</p>

        <h4>后续补充公开说明（不改变原依据）</h4>
        <div v-for="sup in traceState.后续补充公开说明" :key="sup.补充说明号" class="trace-basis">
          <strong>{{ sup.补充说明号 }} → 新采用单 {{ sup.新采用单号 }}（鉴定单 #{{ sup.依据鉴定单id }}）</strong>
          <p class="quote">{{ sup.补充公开文本 }}</p>
          <p class="muted">{{ sup.发起人 }} · {{ sup.发起时间 }} · {{ sup.状态 }}</p>
        </div>
        <p v-if="!traceState.后续补充公开说明.length" class="empty-state">暂无后续补充公开说明。</p>

        <div class="page-actions">
          <button class="btn primary" type="button" @click="traceState = null">关闭</button>
        </div>
      </div>
    </div>

    <!-- ============ 新建发布申请弹窗 ============ -->
    <div v-if="createOpen" class="modal-backdrop" data-testid="create-app-modal" @click.self="createOpen = false">
      <form class="modal" @submit.prevent="submitCreateApp">
        <h3>登记数字版本发布申请</h3>
        <label class="create-field">
          <span>古籍编号 *</span>
          <input v-model="createForm.古籍编号" data-testid="create-app-book" required placeholder="BK-JIA-01" />
        </label>
        <label class="create-field">
          <span>申请标题</span>
          <input v-model="createForm.申请标题" data-testid="create-app-title" placeholder="甲册数字版本发布申请" />
        </label>
        <label class="create-field">
          <span>编辑</span>
          <input v-model="createForm.编辑" data-testid="create-app-editor" />
        </label>
        <label class="create-field">
          <span>正文图像（范围说明）</span>
          <textarea v-model="createForm.正文图像" data-testid="create-app-images" rows="2" placeholder="如：全236页正文图像，600dpi TIFF"></textarea>
        </label>
        <label class="create-field">
          <span>材质说明（拟稿，发布以采用单结论为准）</span>
          <textarea v-model="createForm.材质说明" data-testid="create-app-material" rows="2"></textarea>
        </label>
        <label class="create-field">
          <span>待证年代（只作待证标注，不写成结论）</span>
          <textarea v-model="createForm.待证年代" data-testid="create-app-era" rows="2"></textarea>
        </label>
        <label class="consent-line">
          <input v-model="createForm.同意公开可独立核实部分" type="checkbox" data-testid="create-app-consent" />
          同意公开可独立核实的正文图像与已确认材质说明，待证年代继续保留待证
        </label>
        <p v-if="createError" class="error-text">{{ createError }}</p>
        <div class="page-actions">
          <button class="btn" type="button" @click="createOpen = false">取消</button>
          <button class="btn primary" data-testid="create-app-submit" type="submit" :disabled="createBusy">
            {{ createBusy ? '提交中…' : '提交申请' }}
          </button>
        </div>
      </form>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'

import {
  appraisalApi,
  verdictBadge,
  type Adoption,
  type AppraisalOrder,
  type ApplicationView,
  type PublishApplication,
  type Publication,
  type ScopeItem,
  type Supplement,
  type Trace,
  type Verification,
} from '@/api/appraisal'

const JIA_APP = 'PUBAPP-JIA-01'
const JIA_BOOK = 'BK-JIA-01'

function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : '操作失败，请稍后重试'
}

function badge(code?: string) {
  return verdictBadge(code)
}

// ---------- 页面数据 ----------
const loading = ref(true)
const scenarioReady = ref(false)
const loadError = ref('')
const notice = ref<{ ok: boolean; text: string } | null>(null)
const busyAction = ref('')

const orders = ref<AppraisalOrder[]>([])
const applications = ref<PublishApplication[]>([])
const selectedAppNo = ref(JIA_APP)
const appView = ref<ApplicationView | null>(null)
const adoptions = ref<Adoption[]>([])
const publications = ref<Publication[]>([])
const supplements = ref<Supplement[]>([])

async function loadApp() {
  if (!selectedAppNo.value) return
  try {
    appView.value = await appraisalApi.getApplication(selectedAppNo.value)
  } catch (error) {
    appView.value = null
    loadError.value = errorMessage(error)
  }
}

async function refresh(selectApp?: string) {
  loading.value = true
  loadError.value = ''
  try {
    const [scenario, appList, adoptionList, publicationList, supplementList] = await Promise.all([
      appraisalApi.scenario(),
      appraisalApi.listApplications(),
      appraisalApi.listAdoptions(),
      appraisalApi.listPublications(),
      appraisalApi.listSupplements(),
    ])
    orders.value = scenario.全部鉴定单
    applications.value = appList.items
    adoptions.value = adoptionList.items
    publications.value = publicationList.items
    supplements.value = supplementList.items
    scenarioReady.value = true
    if (selectApp) selectedAppNo.value = selectApp
    if (!applications.value.some((item) => item.申请号 === selectedAppNo.value) && applications.value.length) {
      selectedAppNo.value = applications.value[0].申请号
    }
    await loadApp()
  } catch (error) {
    loadError.value = errorMessage(error)
  } finally {
    loading.value = false
  }
}

function notify(ok: boolean, text: string) {
  notice.value = { ok, text }
}

async function runBusy(key: string, task: () => Promise<void>) {
  if (busyAction.value) return
  busyAction.value = key
  try {
    await task()
  } catch (error) {
    notify(false, errorMessage(error))
  } finally {
    busyAction.value = ''
  }
}

// ---------- 步骤条 ----------
type StepState = 'done' | 'active' | 'warn' | 'wait' | 'todo'
const steps = computed(() => {
  const app = appView.value
  const eraId = Number(app?.scope['待证年代']?.关联鉴定单id ?? 0)
  const eraOrder = orders.value.find((o) => o.id === eraId)
  const eraCode = eraOrder?.核对代码
  const matAdopted = !!app?.adoptions.some((a) => a.适用组件 === 'material')
  const published = !!app?.publication
  const hasSupplement = supplements.value.some((s) => s.原申请号 === selectedAppNo.value)
  const waiting = app?.状态 === '整轮等待中'

  const eraStepState: StepState = hasSupplement || eraCode === 'confirmed'
    ? 'done'
    : eraCode === 'pending_confirmation' || eraCode === 'read_failed'
      ? 'warn'
      : eraCode === 'awaiting_supplement'
        ? 'active'
        : 'todo'

  return [
    { index: 0, label: '提交发布申请', state: (app ? 'done' : 'todo') as StepState, desc: '正文图像 / 材质说明 / 待证年代' },
    {
      index: 1, label: '材质依据核对采用',
      state: matAdopted ? 'done' : 'active',
      desc: matAdopted ? '已取得材质鉴定采用单' : '选择材质鉴定单核对依据',
    },
    {
      index: 2, label: '年代补证与冲突处理',
      state: waiting ? 'wait' : eraStepState,
      desc: waiting ? '已登记整轮等待事项' : eraCode === 'awaiting_supplement' ? '年代待补证，需继续办理' : eraCode === 'pending_confirmation' ? '年代结论已提交，刊行冲突待处理' : eraCode === 'confirmed' ? '年代鉴定已确认' : '等待年代鉴定',
    },
    {
      index: 3, label: '刊行可核实范围',
      state: published ? 'done' : waiting ? 'wait' : 'todo',
      desc: published ? app?.publication?.发布记录号 ?? '已刊行' : waiting ? '整轮等待中' : '图像与材质说明可先行刊行',
    },
    {
      index: 4, label: '回查与补充公开',
      state: hasSupplement ? 'done' : app?.supplement_available ? 'active' : 'todo',
      desc: hasSupplement ? '已发起补充公开说明' : app?.supplement_available ? '年代已确认，可补充公开' : '按采用单回查原结论',
    },
  ]
})

const hasSupplementForApp = computed(() =>
  supplements.value.some((s) => s.原申请号 === selectedAppNo.value),
)

function scopeOrder(key: string): AppraisalOrder | undefined {
  const item: ScopeItem | undefined = appView.value?.scope[key]
  const id = Number(item?.关联鉴定单id ?? 0)
  return orders.value.find((o) => o.id === id)
}

function scopeBadgeClass(item: ScopeItem, key: string): string {
  const code = scopeOrder(key)?.核对代码
  return badge(code).cls
}

// ---------- 核对弹窗 ----------
type VerifyState = {
  order: AppraisalOrder
  verification: Verification | null
  loading: boolean
  error: string
  issued: Adoption | null
  appNo: string
  operator: string
  busy: boolean
}
const verifyState = ref<VerifyState | null>(null)

async function openVerify(order: AppraisalOrder) {
  verifyState.value = {
    order, verification: null, loading: true, error: '', issued: null,
    appNo: selectedAppNo.value, operator: '李芳', busy: false,
  }
  try {
    const result = await appraisalApi.verify(order.id)
    if (verifyState.value && verifyState.value.order.id === order.id) {
      verifyState.value.verification = result.verification
    }
  } catch (error) {
    if (verifyState.value) verifyState.value.error = errorMessage(error)
  } finally {
    if (verifyState.value) verifyState.value.loading = false
  }
}

async function openVerifyById(id: number) {
  const order = orders.value.find((o) => o.id === id)
  if (order) await openVerify(order)
}

function closeVerify() {
  verifyState.value = null
}

async function retryVerify() {
  const state = verifyState.value
  if (!state) return
  state.loading = true
  try {
    const result = await appraisalApi.verify(state.order.id, true)
    state.verification = result.verification
  } catch (error) {
    state.error = errorMessage(error)
  } finally {
    state.loading = false
  }
}

async function submitAdoption() {
  const state = verifyState.value
  if (!state || !state.verification?.adoptable) return
  state.busy = true
  state.error = ''
  try {
    const result = await appraisalApi.adopt({
      鉴定单id: state.order.id,
      发布申请号: state.appNo.trim() || undefined,
      核对人: state.operator.trim() || '编辑',
    })
    if (!result.ok || !result.adoption) {
      state.error = result.message
      notify(false, result.message)
      return
    }
    state.issued = result.adoption
    notify(true, result.message)
    await refresh()
  } catch (error) {
    state.error = errorMessage(error)
  } finally {
    state.busy = false
  }
}

// ---------- 结论提交 ----------
const conclusionState = ref<{ order: AppraisalOrder; text: string; busy: boolean; error: string } | null>(null)

function openConclusion(order: AppraisalOrder) {
  conclusionState.value = { order, text: '', busy: false, error: '' }
}

async function submitConclusion() {
  const state = conclusionState.value
  if (!state) return
  if (!state.text.trim()) {
    state.error = '请填写实质鉴定结论'
    return
  }
  state.busy = true
  state.error = ''
  try {
    const result = await appraisalApi.submitConclusion(state.order.id, {
      鉴定结论: state.text.trim(),
      补证完成: true,
    })
    if (!result.ok) {
      state.error = result.message
      return
    }
    const orderId = state.order.id
    conclusionState.value = null
    notify(true, result.message)
    await refresh()
    const updated = orders.value.find((o) => o.id === orderId)
    if (updated) await openVerify(updated)
  } catch (error) {
    state.error = errorMessage(error)
  } finally {
    if (conclusionState.value) conclusionState.value.busy = false
  }
}

// ---------- 协调员确认 ----------
async function confirmOrder(order: AppraisalOrder) {
  await runBusy(`confirm-${order.id}`, async () => {
    const result = await appraisalApi.expertAction(order.id, '提交鉴定单')
    if (!result.ok) throw new Error(result.message)
    notify(true, result.message)
    await refresh()
  })
}

// ---------- 刊行决策与补充 ----------
async function decide(decision: string) {
  await runBusy(`decide-${decision}`, async () => {
    const result = await appraisalApi.decide(selectedAppNo.value, decision)
    if (!result.ok) throw new Error(result.message)
    notify(true, result.message)
    await refresh()
  })
}

async function doSupplement() {
  const eraId = Number(appView.value?.scope['待证年代']?.关联鉴定单id ?? 0)
  if (!eraId) {
    notify(false, '未找到甲册待证年代对应的鉴定单')
    return
  }
  await runBusy('supplement', async () => {
    const result = await appraisalApi.supplementForApplication(selectedAppNo.value, eraId)
    if (!result.ok) throw new Error(result.message)
    notify(true, result.message)
    await refresh()
  })
}

// ---------- 回查 / 采用单详情 ----------
const traceState = ref<Trace | null>(null)
async function openTrace(publishId: number) {
  try {
    traceState.value = await appraisalApi.trace(publishId)
  } catch (error) {
    notify(false, errorMessage(error))
  }
}

const adoptionState = ref<Adoption | null>(null)
function openAdoption(adoption: Adoption) {
  adoptionState.value = adoption
}
function openAdoptionByNo(no: string) {
  const adoption = adoptions.value.find((a) => a.采用单号 === no)
  if (adoption) adoptionState.value = adoption
}

// ---------- 新建申请 ----------
const createOpen = ref(false)
const createBusy = ref(false)
const createError = ref('')
const createForm = reactive({
  古籍编号: JIA_BOOK,
  申请标题: '',
  编辑: '李芳',
  正文图像: '',
  材质说明: '',
  待证年代: '',
  同意公开可独立核实部分: true,
})

function openCreateApp() {
  createError.value = ''
  createForm.古籍编号 = JIA_BOOK
  createForm.申请标题 = ''
  createForm.编辑 = '李芳'
  createForm.正文图像 = ''
  createForm.材质说明 = ''
  createForm.待证年代 = ''
  createForm.同意公开可独立核实部分 = true
  createOpen.value = true
}

async function submitCreateApp() {
  if (!createForm.古籍编号.trim()) {
    createError.value = '请填写古籍编号'
    return
  }
  createBusy.value = true
  createError.value = ''
  try {
    const body: Record<string, unknown> = {
      古籍编号: createForm.古籍编号.trim(),
      申请标题: createForm.申请标题.trim() || undefined,
      编辑: createForm.编辑.trim() || '编辑',
      同意公开可独立核实部分: createForm.同意公开可独立核实部分,
    }
    if (createForm.正文图像.trim()) body['正文图像'] = { 说明: createForm.正文图像.trim() }
    if (createForm.材质说明.trim()) body['材质说明'] = { 说明: createForm.材质说明.trim() }
    if (createForm.待证年代.trim()) body['待证年代'] = { 说明: createForm.待证年代.trim() }
    const result = await appraisalApi.createApplication(body)
    if (!result.ok || !result.application) {
      createError.value = result.message
      return
    }
    createOpen.value = false
    notify(true, result.message)
    await refresh(result.application.申请号)
  } catch (error) {
    createError.value = errorMessage(error)
  } finally {
    createBusy.value = false
  }
}

async function resetDemo() {
  await runBusy('reset', async () => {
    const result = await appraisalApi.resetDemo()
    notify(true, result.message)
    traceState.value = null
    adoptionState.value = null
    verifyState.value = null
    conclusionState.value = null
    await refresh(JIA_APP)
  })
}

onMounted(() => {
  void refresh()
})
</script>

<style scoped>
.review-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}
.review-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 16px 18px;
}
.panel-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
  flex-wrap: wrap;
  margin-bottom: 12px;
}
.panel-head h3,
.registry-col h3 {
  margin: 0 0 4px;
  font-size: 17px;
  color: #173c32;
}
.panel-sub {
  margin: 0;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.7;
  max-width: 760px;
}
.panel-tools {
  display: flex;
  gap: 10px;
  align-items: flex-end;
  flex-wrap: wrap;
}
.app-select-wrap {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--muted);
}
.app-select-wrap select {
  min-height: 40px;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 6px 10px;
  font: inherit;
  min-width: 240px;
  background: #fff;
}
.danger-ghost {
  color: #b42318;
  border-color: #e0b4ae;
}
.notice {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  border-radius: 8px;
  padding: 10px 14px;
  font-size: 13px;
  margin: 0;
}
.notice-ok { background: #e9f6ec; border: 1px solid #9ed3ac; color: #165c33; }
.notice-err { background: #fdecea; border: 1px solid #f1b4ae; color: #9b1c12; }
.state-line { color: var(--muted); font-size: 13px; }
.muted { color: var(--muted); font-size: 12px; }
.ok-text { color: #165c33; font-size: 13px; font-weight: 600; }

/* 步骤条 */
.stepper {
  list-style: none;
  margin: 8px 0 16px;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
}
.step {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  background: #f6f8f6;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px;
}
.step-dot {
  flex: 0 0 24px;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  display: grid;
  place-items: center;
  font-size: 12px;
  font-weight: 700;
  background: #cbd5e1;
  color: #fff;
}
.step-body { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.step-body strong { font-size: 13px; line-height: 1.4; }
.step-body small { color: var(--muted); font-size: 11px; line-height: 1.5; }
.step-done { border-color: #9ed3ac; background: #eef8f0; }
.step-done .step-dot { background: #22a05a; }
.step-active { border-color: #708c70; background: #eef4ec; }
.step-active .step-dot { background: #175849; }
.step-warn { border-color: #e0b25c; background: #fdf6e7; }
.step-warn .step-dot { background: #c77f1a; }
.step-wait { border-color: #b9c2cc; background: #f1f4f7; }
.step-wait .step-dot { background: #64748b; }

/* 冲突 / 等待 / 刊行 */
.conflict-banner {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: center;
  flex-wrap: wrap;
  border: 1px solid #e0b25c;
  background: #fdf6e7;
  border-radius: 10px;
  padding: 12px 14px;
  margin-bottom: 14px;
}
.conflict-text strong { color: #8a5a08; }
.conflict-text p { margin: 4px 0 0; font-size: 13px; line-height: 1.7; color: #5b4513; max-width: 720px; }
.conflict-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.wait-card,
.publication-card {
  border-radius: 10px;
  padding: 12px 14px;
  margin-bottom: 14px;
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
  flex-wrap: wrap;
}
.wait-card { border: 1px solid #b9c2cc; background: #f1f4f7; }
.publication-card { border: 1px solid #9ed3ac; background: #eef8f0; }
.pub-main { display: flex; flex-direction: column; gap: 4px; font-size: 13px; }
.pub-actions { display: flex; gap: 8px; flex-wrap: wrap; }

/* 范围卡片 */
.scope-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 12px;
  margin-bottom: 14px;
}
.scope-card {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  background: #fff;
}
.scope-open { border-top: 3px solid #22a05a; }
.scope-pending { border-top: 3px solid #c77f1a; background: #fffdf8; }
.scope-card header { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
.scope-card h4 { margin: 0; font-size: 15px; color: #173c32; }
.scope-key { font-size: 12px; color: var(--muted); font-weight: 400; }
.scope-text { margin: 0; font-size: 13px; line-height: 1.7; white-space: pre-wrap; }
.basis-refs { margin: 0; padding-left: 18px; font-size: 12px; color: var(--muted); line-height: 1.7; }
.trace-ref { margin: 0; font-size: 12px; color: #344e40; }
.pending-reason {
  border-top: 1px dashed var(--border);
  padding-top: 8px;
  font-size: 12.5px;
  line-height: 1.7;
  color: #6b4d12;
}
.todo-line { margin-top: 6px; display: flex; flex-wrap: wrap; gap: 4px; align-items: baseline; }
.todo-tag {
  display: inline-block;
  background: #173c32;
  color: #fff;
  border-radius: 4px;
  padding: 1px 7px;
  font-size: 11px;
}
.scope-actions { margin-top: 8px; display: flex; gap: 8px; flex-wrap: wrap; }
.btn.small { min-height: 32px; padding: 4px 10px; font-size: 12.5px; }

/* 徽标 */
.badge {
  display: inline-block;
  border-radius: 999px;
  padding: 2px 10px;
  font-size: 12px;
  white-space: nowrap;
  border: 1px solid transparent;
}
.badge-ok { background: #e9f6ec; color: #165c33; border-color: #9ed3ac; }
.badge-warn { background: #fdf6e7; color: #8a5a08; border-color: #e0b25c; }
.badge-danger { background: #fdecea; color: #9b1c12; border-color: #f1b4ae; }
.badge-error { background: #fbe4e2; color: #8a1408; border-color: #e59a92; }
.badge-muted { background: #eef1f4; color: #475569; border-color: #cbd5e1; }

/* 版本说明 */
.description-box {
  border: 1px solid var(--border);
  border-radius: 10px;
  background: #fafcf9;
  padding: 12px 14px;
  margin-bottom: 14px;
}
.description-box h4 { margin: 0 0 8px; font-size: 14px; color: #173c32; }
.description-text {
  white-space: pre-wrap;
  font-size: 14px;
  line-height: 1.9;
  background: #fff;
  border-left: 4px solid #708c70;
  padding: 10px 12px;
  border-radius: 0 8px 8px 0;
}
.adoption-chips { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }
.adoption-chip {
  border: 1px solid #708c70;
  background: #eef4ec;
  color: #163e32;
  border-radius: 999px;
  padding: 4px 12px;
  font-size: 12px;
  cursor: pointer;
}
.adoption-chip:hover { background: #dce9cc; }

.todo-panel {
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 12px 14px;
  background: #fff;
}
.todo-panel h4 { margin: 0 0 8px; font-size: 14px; }
.todo-panel ul { margin: 0; padding-left: 0; list-style: none; display: flex; flex-direction: column; gap: 6px; }
.todo-panel li { font-size: 13px; line-height: 1.7; }
.todo-kind {
  display: inline-block;
  min-width: 96px;
  background: #e6ede7;
  color: #344e40;
  border-radius: 4px;
  padding: 0 8px;
  font-size: 11px;
  margin-right: 6px;
  text-align: center;
}

.review-table .reason-cell { min-width: 260px; max-width: 420px; font-size: 12.5px; line-height: 1.6; }
.todo-mini { margin-top: 4px; }
.compact th, .compact td { padding: 8px 10px; font-size: 12.5px; vertical-align: top; }

.registry-grid {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr);
  gap: 18px;
  align-items: start;
}
.registry-col { min-width: 0; }
.sup-head { margin-top: 18px; }

/* 弹窗 */
.modal-wide { width: min(860px, 100%); }
.modal-meta { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; color: var(--muted); font-size: 13px; margin-bottom: 10px; }
.verify-reason { border-radius: 8px; padding: 10px 12px; font-size: 13px; line-height: 1.8; margin: 8px 0 12px; }
.reason-ok { background: #e9f6ec; border: 1px solid #9ed3ac; color: #165c33; }
.reason-pending { background: #fdf6e7; border: 1px solid #e0b25c; color: #6b4d12; }
.pending-empty-modal {
  border: 1px dashed #e0b25c;
  background: #fffdf8;
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.8;
  margin-bottom: 12px;
}
.basis-table { margin-bottom: 12px; }
.adopt-form { border-top: 1px solid var(--border); padding-top: 12px; }
.adopt-form h4 { margin: 0 0 8px; }
.issued-card {
  margin-top: 14px;
  border: 1px solid #9ed3ac;
  background: #eef8f0;
  border-radius: 10px;
  padding: 12px 14px;
  font-size: 13px;
  line-height: 1.8;
}
.detail-dl { display: grid; grid-template-columns: 110px 1fr; gap: 8px 12px; margin: 12px 0; }
.detail-dl dt { color: var(--muted); font-size: 12px; }
.detail-dl dd { margin: 0; font-size: 13px; line-height: 1.7; }
.quote { background: #f6f8f6; border-left: 3px solid #708c70; padding: 8px 10px; border-radius: 0 6px 6px 0; white-space: pre-wrap; }
.mono { font-family: 'IBM Plex Mono', monospace; font-size: 12px; }
.trace-basis { border: 1px solid var(--border); border-radius: 10px; padding: 10px 12px; margin-bottom: 10px; }
.trace-basis-head { display: flex; justify-content: space-between; gap: 10px; align-items: center; flex-wrap: wrap; }
.consent-line { display: flex; gap: 8px; align-items: flex-start; font-size: 13px; margin: 10px 0; line-height: 1.6; }
.create-field textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
  font: inherit;
  resize: vertical;
}

@media (max-width: 1100px) {
  .stepper { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .registry-grid { grid-template-columns: 1fr; }
}
@media (max-width: 720px) {
  .stepper { grid-template-columns: 1fr; }
  .detail-dl { grid-template-columns: 1fr; }
  .detail-dl dt { margin-top: 4px; }
}
</style>
