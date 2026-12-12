<template>
  <view class="site-assistant">
    <SiteHeader current="assistant" />
  <view class="page assistant-page">
    <!-- 未登录引导 -->
    <view v-if="!state.user" class="panel empty">
      <view class="hero-icon" aria-label="AI 助手图标">✦</view>
      <view class="title" style="margin-bottom: 6px">AI 志愿规划助手</view>
      <view class="sub">
        使用 2025 年仿真数据，按你的分数、批次与偏好生成志愿草稿，供模拟练习。
      </view>
      <view class="actions" style="justify-content: center; margin-top: 14px">
        <button class="primary" @tap="goAuth">登录 / 注册</button>
        <button class="btn" @tap="tryDemo">一键体验</button>
      </view>
    </view>

    <template v-else>
      <!-- 顶部档案 + 全批次选择条 -->
      <view class="panel top-card">
        <view class="between">
          <view class="row">
            <text class="ai-badge">AI 规划引擎</text>
            <text class="sub">
              {{ state.user.first_subject }} {{ state.user.score }}分 · 位次 {{ fmt(state.user.rank) }}
            </text>
          </view>
          <text class="link" @tap="goPlan">查看志愿表 →</text>
        </view>

        <!-- 5 大批次切换 -->
        <scroll-view scroll-x class="strip" style="margin-top: 10px">
          <button
            v-for="b in batchList"
            :key="b.value"
            class="chip"
            :class="{ on: selectedBatch === b.value }"
            @tap="pickBatch(b.value)"
          >
            {{ b.label }}
          </button>
        </scroll-view>

        <!-- 子类别切换（提前批 / 专项计划） -->
        <scroll-view v-if="currentSubTypes.length" scroll-x class="strip" style="margin-top: 6px">
          <button
            v-for="sub in currentSubTypes"
            :key="sub"
            class="chip sub-chip"
            :class="{ on: selectedSubType === sub }"
            @tap="selectedSubType = sub"
          >
            {{ sub }}
          </button>
        </scroll-view>

        <view class="batch-rule-tip">
          当前批次上限 <text class="bold">{{ currentLimit }}</text> 个专业组 · {{ currentBatchNote }}
        </view>
      </view>

      <!-- 快捷需求模板 -->
      <view class="panel quick-card">
        <view class="sub" style="font-weight: 600; margin-bottom: 6px">快捷一键生成（也可在下方自由输入需求）</view>
        <view class="chips">
          <button
            v-for="tpl in quickTemplates"
            :key="tpl.label"
            class="chip"
            @tap="sendPrompt(tpl.prompt, tpl.batch, tpl.sub, tpl.strategy)"
          >
            {{ tpl.label }}
          </button>
        </view>
      </view>

      <!-- 对话流 -->
      <view class="chat-list">
        <view v-if="!messages.length" class="panel welcome-card">
          <view class="title" style="font-size: 15px">告诉我你的志愿诉求，我来直接排表</view>
          <view class="sub" style="margin-top: 6px; line-height: 1.6">
            例如：“想留在合肥或长三角学计算机/电子信息，不要中外合作和民办，学费不超过1万，帮我配一份稳妥的普通本科批志愿表”；或者直接点上方切换「本科提前批·公安」「免费医学定向」「专项计划」「高职专科批」。
          </view>
        </view>

        <view v-for="(msg, idx) in messages" :key="idx" class="msg-wrap" :class="msg.role">
          <!-- 用户消息 -->
          <view v-if="msg.role === 'user'" class="bubble user-bubble">
            {{ msg.text }}
          </view>

          <!-- AI 回复 + 可落库志愿表草案卡片 -->
          <view v-else class="bubble ai-bubble">
            <view class="between" style="margin-bottom: 6px">
              <text class="ai-label" aria-label="皖志愿 AI 规划师">✦ 皖志愿 AI 规划师</text>
              <text class="mode-tag">{{ msg.data?.mode === 'qwen' ? 'Qwen + 规则引擎' : '确定性规则引擎' }}</text>
            </view>

            <view class="reply-text">{{ msg.data?.reply }}</view>

            <!-- 已识别约束标签 -->
            <view v-if="msg.data" class="constraint-row">
              <text class="c-tag">{{ msg.data.batch_type }}{{ msg.data.batch_sub_type ? '·' + msg.data.batch_sub_type : '' }}</text>
              <text class="c-tag">{{ msg.data.strategy_label }}</text>
              <text v-for="p in (msg.data.parsed_constraints?.preferred_provinces || [])" :key="'p' + p" class="c-tag">
                地域:{{ p }}
              </text>
              <text v-for="m in (msg.data.parsed_constraints?.preferred_majors || [])" :key="'m' + m" class="c-tag">
                意向:{{ m }}
              </text>
              <text v-if="msg.data.parsed_constraints?.max_tuition" class="c-tag">
                学费≤{{ msg.data.parsed_constraints.max_tuition }}
              </text>
            </view>

            <!-- 志愿表草案卡片 -->
            <view v-if="msg.data?.draft_items?.length" class="draft-card">
              <view class="between">
                <text class="draft-title">{{ msg.data.suggested_plan_name }}</text>
                <text class="score-pill">健康分 {{ msg.data.health_score }}</text>
              </view>

              <view class="dist-row">
                <text class="pill rush">冲 {{ (msg.data.gradient_counts['冲'] || 0) + (msg.data.gradient_counts['难冲'] || 0) }}</text>
                <text class="pill steady">稳 {{ msg.data.gradient_counts['稳'] || 0 }}</text>
                <text class="pill safe">保 {{ (msg.data.gradient_counts['保'] || 0) + (msg.data.gradient_counts['超保'] || 0) }}</text>
                <text class="sub">共 {{ msg.data.draft_items.length }}/{{ msg.data.batch_limit }} 组</text>
              </view>

              <view v-if="msg.data.simulation_summary" class="sim-box">
                <text class="sim-k">模拟投档：</text>
                <text class="sim-v">
                  {{ msg.data.simulation_summary.projected_label || msg.data.simulation_summary.outcome }}
                  <text v-if="msg.data.simulation_summary.allocated_major">
                    （拟录 {{ msg.data.simulation_summary.allocated_major }}）
                  </text>
                  · 录取概率 {{ msg.data.simulation_summary.admit_probability }}%
                </text>
              </view>

              <!-- 候选专业组列表 -->
              <view class="draft-list">
                <view
                  v-for="item in (msg.expanded ? msg.data.draft_items : msg.data.draft_items.slice(0, 6))"
                  :key="item.group_id"
                  class="draft-row"
                >
                  <view class="between">
                    <text class="draft-school">
                      #{{ item.order_no }} {{ item.school_name }} {{ item.group_code }}组
                    </text>
                    <view class="row">
                      <text class="rule-mini">{{ item.major_rule }}</text>
                      <text class="badge" :class="tone(item.gradient_tag)">{{ item.gradient_tag }}</text>
                    </view>
                  </view>
                  <view class="sub" style="margin-top: 2px">
                    {{ item.province }}·{{ item.city }} · 2025最低 {{ item.min_score }}分 / {{ fmt(item.min_rank) }}位 ·
                    <text :style="{ color: item.allow_obey_adjustment ? '#16a34a' : '#dc2626' }">
                      {{ item.allow_obey_adjustment ? (item.obey_adjustment ? '服从调剂' : '不服从') : '不设专业服从' }}
                    </text>
                  </view>
                  <view v-if="item.selected_majors?.length" class="major-preview">
                    <text v-for="(mn, mi) in item.selected_majors" :key="mn" class="mpill">
                      {{ mi + 1 }}.{{ mn }}
                    </text>
                  </view>
                </view>
              </view>

              <view v-if="msg.data.draft_items.length > 6" class="expand-row" @tap="msg.expanded = !msg.expanded">
                <text class="link">
                  {{ msg.expanded ? '收起列表 ▲' : '展开全部 ' + msg.data.draft_items.length + ' 个专业组 ▼' }}
                </text>
              </view>

              <!-- 风险提示 -->
              <view v-if="msg.data.risk_warnings?.length" class="warn-box">
                <view v-for="(w, wi) in msg.data.risk_warnings.slice(0, 3)" :key="wi" class="warn-line" aria-label="风险提示">
                  ⚠ {{ w.message }}
                </view>
              </view>

              <!-- 一键落库操作 -->
              <view class="actions" style="margin-top: 10px">
                <button
                  class="primary"
                  style="flex: 1"
                  :disabled="applying"
                  @tap="applyDraft(msg.data, true)"
                >
                  一键新建方案并保存
                </button>
                <button
                  v-if="state.plan"
                  class="btn"
                  :disabled="applying"
                  @tap="applyDraft(msg.data, false)"
                >
                  覆盖当前志愿表
                </button>
              </view>
            </view>

            <!-- 快捷追问微调 -->
            <view v-if="msg.data?.follow_up_suggestions?.length" class="chips" style="margin-top: 8px">
              <button
                v-for="fu in msg.data.follow_up_suggestions"
                :key="fu"
                class="chip fu-chip"
                @tap="sendPrompt(fu)"
              >
                {{ fu }}
              </button>
            </view>
          </view>
        </view>
      </view>

      <!-- 内联错误提示 -->
      <view v-if="inlineError" class="warning high" style="border-radius: 10px; margin-bottom: 10px" role="alert">
        {{ inlineError }}
      </view>

      <!-- 底部固定输入栏 -->
      <view class="composer">
        <input
          class="composer-input"
          v-model="inputText"
          placeholder="输入需求，如：长三角计算机、学费不超1万、保专业..."
          confirm-type="send"
          @confirm="sendPrompt()"
        />
        <button class="primary send-btn" :disabled="sending" @tap="sendPrompt()">
          {{ sending ? '排表中' : '生成' }}
        </button>
      </view>
    </template>
  </view>
  </view>
</template>

<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref, computed, nextTick } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import { request, notice } from '../../utils/request'
import {
  state,
  loadSession,
  demoLogin,
  refreshPlans,
  confirmReplace,
  selectPlan,
  tone,
  fmt,
  goAuth,
  goPlan
} from '../../utils/store'

const batchList = [
  { label: '普通本科批 (45)', value: '本科批' },
  { label: '本科提前批 (20/1)', value: '本科提前批' },
  { label: '专项计划 (20/1)', value: '专项计划' },
  { label: '专科提前批 (20/1)', value: '高职专科提前批' },
  { label: '高职专科批 (45)', value: '高职专科批' }
]

const subTypeMap = {
  本科提前批: ['公安', '军事', '公费师范', '优师专项', '免费医学定向', '农技推广人才定向', '司法及应急消防', '其他类'],
  专项计划: ['国家专项', '地方专项', '高校专项'],
  高职专科提前批: ['定向培养军士', '免费医学定向', '司法', '其他类']
}

const selectedBatch = ref('本科批')
const selectedSubType = ref('')
const inputText = ref('')
const sending = ref(false)
const applying = ref(false)
const inlineError = ref('')
const messages = ref([])

function scrollToBottom() {
  nextTick(() => {
    uni.pageScrollTo({ scrollTop: 999999, duration: 220 })
  })
}

const currentSubTypes = computed(() => subTypeMap[selectedBatch.value] || [])

const currentLimit = computed(() => {
  const bt = selectedBatch.value
  const sub = selectedSubType.value
  if (bt === '本科提前批' || bt === '高职专科提前批') {
    return ['司法', '司法及应急消防', '其他类'].includes(sub) ? 1 : 20
  }
  if (bt === '专项计划') {
    return sub === '高校专项' ? 1 : 20
  }
  return 45
})

const currentBatchNote = computed(() => {
  const bt = selectedBatch.value
  const sub = selectedSubType.value
  if (sub === '免费医学定向' || sub === '农技推广人才定向') {
    return '平行志愿，不设专业服从，须签定向协议'
  }
  if (sub === '高校专项' || sub === '司法及应急消防' || sub === '司法' || sub === '其他类') {
    return '非平行志愿，仅限填报 1 个专业组'
  }
  if (bt === '本科提前批' || bt === '高职专科提前批') {
    return '提前批各类互斥，仅可选报一类'
  }
  if (bt === '专项计划') {
    return '投档次序：国家专项 → 地方专项 → 高校专项'
  }
  return '平行志愿，每组 6 专业 + 专业服从'
})

const quickTemplates = [
  { label: '稳妥均衡 20 组', prompt: '按我的成绩生成一份稳妥均衡的普通本科批志愿表', batch: '本科批', sub: '', strategy: 'balanced' },
  { label: '保专业 · 计算机/电子', prompt: '保专业优先，重点看计算机、电子信息、人工智能，尽量长三角', batch: '本科批', sub: '', strategy: 'major_first' },
  { label: '性价比 · 拒中外合作', prompt: '低学费性价比优先，不要中外合作和民办，学费不超过1万', batch: '本科批', sub: '', strategy: 'value_first' },
  { label: '提前批 · 公安', prompt: '帮我规划本科提前批公安类志愿', batch: '本科提前批', sub: '公安', strategy: 'balanced' },
  { label: '提前批 · 免费医学定向', prompt: '帮我规划本科提前批免费医学定向志愿', batch: '本科提前批', sub: '免费医学定向', strategy: 'balanced' },
  { label: '专项 · 地方专项', prompt: '帮我规划地方专项计划志愿', batch: '专项计划', sub: '地方专项', strategy: 'balanced' },
  { label: '高职专科批', prompt: '帮我规划一份高职专科批公办双高院校志愿表', batch: '高职专科批', sub: '', strategy: 'balanced' }
]

function pickBatch(bt) {
  selectedBatch.value = bt
  const subs = subTypeMap[bt] || []
  selectedSubType.value = subs.length ? subs[0] : ''
}

async function tryDemo() {
  await demoLogin()
}

async function sendPrompt(customText = null, customBatch = null, customSub = null, customStrategy = null) {
  if (sending.value) return
  inlineError.value = ''
  const text = (customText !== null ? customText : inputText.value).trim()
  if (!text) {
    inlineError.value = '请先输入你的志愿需求，或点击上方快捷模板'
    return
  }
  if (customBatch) {
    selectedBatch.value = customBatch
    selectedSubType.value = customSub || ''
  }
  if (customText === null) inputText.value = ''

  messages.value.push({ role: 'user', text })
  scrollToBottom()
  sending.value = true
  try {
    const body = {
      prompt: text,
      batch_type: customBatch ? customBatch : (selectedBatch.value !== '本科批' ? selectedBatch.value : null),
      batch_sub_type: (customBatch ? customSub : selectedSubType.value) || null,
      strategy: customStrategy || null
    }
    const res = await request('/ai/assistant/generate', 'POST', body, 'AI 正在排表与模拟投档')
    // 同步后端识别出的批次
    if (res.batch_type) selectedBatch.value = res.batch_type
    selectedSubType.value = res.batch_sub_type || ''
    messages.value.push({ role: 'assistant', data: res, expanded: false })
    scrollToBottom()
  } catch (err) {
    inlineError.value = err?.message || '生成失败，请稍后重试'
  } finally {
    sending.value = false
  }
}

async function applyDraft(draft, createNew) {
  if (applying.value || !draft?.draft_items?.length) return
  applying.value = true
  try {
    if (!createNew && !(await confirmReplace(state.plan))) return
    const items = draft.draft_items.map((d) => ({
      group_id: d.group_id,
      selected_majors: d.selected_majors || [],
      obey_adjustment: d.allow_obey_adjustment ? d.obey_adjustment : false,
      advisor_comment: d.reason || null
    }))
    const saved = await request(
      '/ai/assistant/apply',
      'POST',
      {
        plan_id: createNew ? null : state.plan?.id || null,
        create_new: createNew,
        plan_name: draft.suggested_plan_name,
        batch_type: draft.batch_type,
        batch_sub_type: draft.batch_sub_type || null,
        replace_existing: true,
        items
      },
      '正在写入志愿表'
    )
    await refreshPlans(saved.id)
    await selectPlan(saved.id)
    notice(createNew ? '已新建志愿方案，正在跳转' : '已更新当前志愿表')
    setTimeout(() => goPlan(), 400)
  } finally {
    applying.value = false
  }
}

onShow(async () => {
  await loadSession()
  if (state.user) await refreshPlans()
})
</script>

<style scoped>
.assistant-page {
  padding-bottom: 92px;
}
.hero-icon {
  font-size: 36px;
  color: #2563eb;
  margin-bottom: 6px;
}
.top-card {
  border-top: 3px solid #2563eb;
}
.ai-badge {
  background: #2563eb;
  color: #fff;
  font-size: 12px;
  font-weight: 700;
  padding: 2px 8px;
  border-radius: 999px;
}
.strip {
  white-space: nowrap;
}
.strip .chip {
  display: inline-block;
  margin-right: 6px;
}
.sub-chip {
  font-size: 12px;
  background: #f1f5f9;
}
.batch-rule-tip {
  margin-top: 8px;
  padding: 6px 10px;
  border-radius: 8px;
  background: #eff6ff;
  color: #1e40af;
  font-size: 12px;
}
.bold {
  font-weight: 700;
}
.quick-card {
  margin-top: 10px;
}
.chat-list {
  margin-top: 10px;
}
.welcome-card {
  border-left: 3px solid #2563eb;
}
.msg-wrap {
  margin-bottom: 12px;
  display: flex;
  flex-direction: column;
}
.msg-wrap.user {
  align-items: flex-end;
}
.msg-wrap.assistant {
  align-items: stretch;
}
.bubble {
  border-radius: 14px;
  padding: 12px;
  font-size: 13px;
  line-height: 1.55;
}
.user-bubble {
  max-width: 85%;
  background: #2563eb;
  color: #fff;
  border-bottom-right-radius: 4px;
}
.ai-bubble {
  background: #fff;
  border: 1px solid #e2e8f0;
  border-bottom-left-radius: 4px;
}
.ai-label {
  font-weight: 700;
  color: #1e3a8a;
  font-size: 13px;
}
.mode-tag {
  font-size: 12px;
  color: #475569;
  background: #f1f5f9;
  padding: 2px 7px;
  border-radius: 999px;
}
.reply-text {
  white-space: pre-wrap;
  color: #1e293b;
}
.constraint-row {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 8px;
}
.c-tag {
  font-size: 12px;
  color: #1d4ed8;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  padding: 2px 7px;
  border-radius: 999px;
}
.draft-card {
  margin-top: 10px;
  padding: 10px;
  border-radius: 10px;
  background: #f8fafc;
  border: 1px solid #dbeafe;
}
.draft-title {
  font-weight: 700;
  font-size: 14px;
  color: #0f172a;
}
.score-pill {
  font-size: 12px;
  font-weight: 700;
  color: #15803d;
  background: #dcfce7;
  padding: 2px 8px;
  border-radius: 999px;
}
.dist-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
  flex-wrap: wrap;
}
.pill {
  font-size: 12px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: 999px;
}
.pill.rush {
  background: #fee2e2;
  color: #b91c1c;
}
.pill.steady {
  background: #fef3c7;
  color: #b45309;
}
.pill.safe {
  background: #dcfce7;
  color: #15803d;
}
.sim-box {
  margin-top: 8px;
  padding: 6px 8px;
  border-radius: 8px;
  background: #fff;
  border: 1px solid #e2e8f0;
  font-size: 12px;
}
.sim-k {
  font-weight: 700;
  color: #2563eb;
}
.sim-v {
  color: #334155;
}
.draft-list {
  margin-top: 8px;
}
.draft-row {
  padding: 8px 0;
  border-top: 1px dashed #e2e8f0;
}
.draft-school {
  font-weight: 600;
  font-size: 13px;
  color: #0f172a;
}
.rule-mini {
  font-size: 12px;
  color: #475569;
  background: #e2e8f0;
  padding: 1px 6px;
  border-radius: 4px;
  margin-right: 4px;
}
.major-preview {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-top: 4px;
}
.mpill {
  font-size: 12px;
  color: #334155;
  background: #fff;
  border: 1px solid #e2e8f0;
  padding: 1px 6px;
  border-radius: 4px;
}
.expand-row {
  text-align: center;
  padding: 6px 0 2px;
}
.warn-box {
  margin-top: 8px;
  padding: 6px 8px;
  border-radius: 8px;
  background: #fff7ed;
  border: 1px solid #fed7aa;
}
.warn-line {
  font-size: 12px;
  color: #c2410c;
  line-height: 1.45;
}
.fu-chip {
  font-size: 12px;
  background: #f8fafc;
}
.composer {
  max-width: 900px;
  margin: auto;
  box-sizing: border-box;
  position: fixed;
  left: 0;
  right: 0;
  bottom: var(--window-bottom, 50px);
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  background: #fff;
  border-top: 1px solid #e2e8f0;
  z-index: 90;
}
.composer-input {
  flex: 1;
  height: 38px;
  padding: 0 12px;
  border-radius: 999px;
  background: #f1f5f9;
  font-size: 13px;
}
.send-btn {
  height: 38px;
  line-height: 38px;
  padding: 0 16px;
  border-radius: 999px;
  font-size: 13px;
}
</style>
