<template>
  <view class="site-plan">
    <SiteHeader current="plan" />
  <view class="page">
    <view v-if="!state.user" class="panel empty">
      <view class="title" style="margin-bottom: 6px">登录后管理你的志愿方案</view>
      <view class="sub">按批次保存多套方案，可生成草稿、检查风险和导出 Excel 草表。</view>
      <view v-if="state.trial" class="sub" style="margin-top: 8px">注册时可沿用试算成绩。一键体验使用共享的示例档案。</view>
      <view class="actions" style="justify-content: center; margin-top: 14px">
        <button class="primary" @tap="goAuth">登录 / 注册</button>
        <button class="btn" @tap="tryDemo">一键体验</button>
      </view>
    </view>

    <template v-else>
      <view class="between">
        <text class="title">我的志愿方案</text>
        <button class="primary" @tap="openName(false)">＋ 新建方案</button>
      </view>
      <view class="plan-batches">
        <button v-for="entry in batchOptions" :key="entry.value" class="small" :class="{on:entry.value===viewBatch}" @tap="showBatch(entry.value)">
          {{entry.value}} · {{batchCounts[entry.value] || 0}}
        </button>
      </view>
      <scroll-view v-if="batchPlans.length" scroll-x class="strip">
        <button
          v-for="p in batchPlans"
          :key="p.id"
          class="btn choice"
          :class="{ on: p.id === state.plan?.id }"
          @tap="switchTo(p.id)"
        >
          {{ p.plan_name }}{{ p.batch_sub_type && !p.plan_name.includes(p.batch_sub_type) ? ' · ' + p.batch_sub_type : '' }}
        </button>
      </scroll-view>

      <template v-if="plan">
        <view class="panel">
          <view class="between">
            <view class="row">
              <text class="title">{{ plan.plan_name }}</text>
              <text class="batch-tag">
                {{ plan.batch_type || '本科批' }}{{ plan.batch_sub_type ? ' · ' + plan.batch_sub_type : '' }}
              </text>
            </view>
            <text class="sub">{{ plan.items.length }} / {{ plan.batch_limit || 45 }}</text>
          </view>
          <view class="meter">
            <view :style="{ width: Math.min(100, (100 * plan.items.length) / (plan.batch_limit || 45)) + '%' }" />
          </view>
          <view class="actions">
            <button class="small" @tap="openName(true)">重命名</button>
            <button class="small danger" @tap="removePlan">删除方案</button>
            <button class="small on" @tap="openFill">一键生成草稿</button>
            <button class="small" @tap="autoSort">一键防倒挂</button>
          </view>
          <view class="actions sep">
            <button class="btn on" @tap="runSimulate">投档模拟</button>
            <button class="btn" @tap="check">风险体检</button>
            <button class="btn" @tap="diagnose">AI 志愿诊断</button>
            <button class="small" @tap="exportExcel">导出 Excel</button>
            <button class="link" @tap="copy">复制清单</button>
          </view>
        </view>

        <!-- 平行志愿投档模拟结果 -->
        <view v-if="sim" class="panel">
          <view class="between">
            <text class="title">平行志愿投档模拟</text>
            <text
              class="badge"
              :class="sim.outcome === '本科批录取' ? 'safe' : 'rush'"
            >
              {{ sim.outcome }}
            </text>
          </view>
          <view class="sub" style="margin-top: 6px">
            考生：{{ sim.student.first_subject }} {{ sim.student.score }} 分（位次 {{ fmt(sim.student.rank) }}）
            <text v-if="sim.batch_line.score">
              · 本科线 {{ sim.batch_line.score }} 分（{{ sim.batch_line.passed ? '已过线' : '未过线' }}）
            </text>
          </view>

          <view class="sim-prob-row" @tap="showSimDisclaimer">
            <text class="prob-pill prob-high">模拟录取 {{ sim.outcome_probability['录取'] }}% <text class="info-icon">ⓘ</text></text>
            <text class="prob-pill prob-mid">模拟退档 {{ sim.outcome_probability['退档'] }}% <text class="info-icon">ⓘ</text></text>
            <text class="prob-pill prob-low">模拟滑档 {{ sim.outcome_probability['滑档'] }}% <text class="info-icon">ⓘ</text></text>
          </view>

          <view v-if="sim.projected_group" class="projected-box">
            <view class="between">
              <text class="proj-title">
                预计投出：第 {{ sim.projected_group.order_no }} 志愿 · {{ sim.projected_group.school_name }} {{ sim.projected_group.group_code }}组
              </text>
              <text v-if="sim.major_allocation" class="sub">{{ sim.major_allocation.method }}</text>
            </view>
            <view v-if="sim.major_allocation" style="margin-top: 6px">
              <view v-if="sim.major_allocation.is_adjusted" class="adjust-alert">
                ⚠ 可能被调剂至：{{ sim.major_allocation.adjusted_to }}
              </view>
              <view v-else-if="sim.major_allocation.allocated_major" class="sub">
                模拟录取专业：<text style="font-weight: 700; color: #0f172a">{{ sim.major_allocation.allocated_major }}</text>
                （{{ sim.major_allocation.user_top_choice_hit ? '命中第一专业志愿' : '命中后序专业志愿' }}）
              </view>
              <view v-else class="adjust-alert">
                ⚠ 所选专业均未达线且不服从调剂，存在退档风险（模拟退档概率 {{ sim.major_allocation.return_to_batch_risk }}% <text class="info-icon" @tap.stop="showSimDisclaimer">ⓘ</text>）
              </view>
            </view>
          </view>

          <view v-if="sim.suggestions?.length" class="sim-tips">
            <view v-for="(s, idx) in sim.suggestions" :key="idx" class="sub">• {{ s }}</view>
          </view>

          <view v-if="sim.trace?.length" class="trace-list">
            <view class="between" style="margin: 8px 0 4px">
              <text class="sub" style="font-weight: 600">检索轨迹（共 {{ sim.trace.length }} 组）</text>
              <text class="link" @tap="showFullTrace = !showFullTrace">
                {{ showFullTrace ? '收起轨迹 ▲' : '展开全部 ▼' }}
              </text>
            </view>
            <view
              v-for="t in (showFullTrace ? sim.trace : sim.trace.slice(0, 8))"
              :key="t.order_no"
              class="trace-row"
              :class="{
                'trace-hit': t.state === '投档成功',
                'trace-skip': t.state === '跳过'
              }"
            >
              <view class="between">
                <text class="trace-name">
                  #{{ t.order_no }} {{ t.school_name }} {{ t.group_code }}组
                </text>
                <view class="row">
                  <text v-if="t.admit_probability > 0" class="sub" @tap.stop="showSimDisclaimer">
                    {{ t.admit_probability }}% ⓘ
                  </text>
                  <text
                    class="badge"
                    :class="t.state === '投档成功' ? 'safe' : t.state === '跳过' ? 'skip-badge' : 'rush'"
                  >
                    {{ t.state }}
                  </text>
                </view>
              </view>
              <view class="sub" style="margin-top: 2px">{{ t.reason }}</view>
            </view>
          </view>
          <view class="disclaimer-bar" style="margin-top: 8px">{{ sim.disclaimer }}</view>
        </view>

        <!-- 风险体检结果 -->
        <view v-if="risk" id="risk-panel" class="panel">
          <view class="between">
            <view class="row">
              <text class="title">风险体检</text>
              <text
                class="badge"
                :class="risk.health_score >= 85 ? 'safe' : risk.health_score >= 70 ? 'steady' : 'rush'"
              >
                {{ risk.score_level }}
              </text>
            </view>
            <text class="number">{{ risk.health_score }} / 100</text>
          </view>

          <view v-if="risk.category_breakdown" class="breakdown-row">
            <view v-for="(cat, key) in risk.category_breakdown" :key="key" class="cat-box">
              <view class="sub">{{ cat.label }}</view>
              <view class="cat-val">-{{ cat.deducted }} / {{ cat.cap }}</view>
            </view>
          </view>

          <view class="sub" style="margin: 6px 0 8px">
            难冲 {{ risk.summary.gradient_counts['难冲'] || 0 }} ·
            冲 {{ risk.summary.gradient_counts['冲'] || 0 }} ·
            稳 {{ risk.summary.gradient_counts['稳'] || 0 }} ·
            保 {{ risk.summary.gradient_counts['保'] || 0 }} ·
            超保 {{ risk.summary.gradient_counts['超保'] || 0 }}
          </view>

          <view v-if="risk.inversion_count > 0 && risk.suggested_order?.length" class="actions" style="margin-bottom: 8px">
            <button class="primary small-primary" @tap="adoptSuggestedOrder">
              一键采纳建议顺序（修复 {{ risk.inversion_count }} 处倒挂）
            </button>
          </view>

          <view v-if="risk.top_3_issues?.length" class="top-issues">
            <view class="sub" style="font-weight: 600; margin-bottom: 4px">优先处理项（Top {{ risk.top_3_issues.length }}）</view>
            <view
              v-for="(w, i) in risk.top_3_issues"
              :key="'top-' + i"
              class="warning"
              :class="w.level"
            >
              <text>{{ levels[w.level] }} · {{ w.message }}</text>
              <view v-if="w.affected_orders.length" class="sub">
                涉及志愿 {{ w.affected_orders.join('、') }}
              </view>
            </view>
          </view>

          <view class="between" style="margin-top: 6px">
            <text class="sub">全部体检明细（{{ risk.warnings.length }} 条）</text>
            <text class="link" @tap="showAllWarnings = !showAllWarnings">
              {{ showAllWarnings ? '收起明细 ▲' : '展开全部 ▼' }}
            </text>
          </view>
          <template v-if="showAllWarnings">
            <view
              v-for="(w, i) in risk.warnings"
              :key="i"
              class="warning"
              :class="w.level"
            >
              <text>{{ levels[w.level] }} · {{ w.message }}</text>
              <view v-if="w.affected_orders.length" class="sub">
                涉及志愿 {{ w.affected_orders.join('、') }}
              </view>
            </view>
          </template>
        </view>

        <view v-if="plan.ai_report" class="panel">
          <view class="between">
            <text class="title">志愿诊断</text>
            <text class="badge steady">{{ modeLabel }}</text>
          </view>
          <text class="report">{{ plan.ai_report }}</text>
          <view class="disclaimer-bar" style="margin-top: 10px">{{ DATA_DISCLAIMER }}</view>
        </view>

        <view class="between section">
          <text>志愿顺序（共 {{ plan.items.length }} 组）</text>
          <text class="link" @tap="matchPlan">＋ 去选校</text>
        </view>

        <view v-if="!plan.items.length" class="panel empty">
          <view>方案还是空的，可以一键生成初始草稿或去智能选校手动挑选</view>
          <view class="actions" style="justify-content: center; margin-top: 10px">
            <button class="primary" @tap="openFill">一键生成草稿</button>
            <button class="btn" @tap="matchPlan">去智能选校</button>
          </view>
        </view>

        <view
          v-for="(item, i) in plan.items"
          :key="item.id"
          class="card"
          :class="{ wasted: isWasted(item.order_no) }"
        >
          <view class="between">
            <view class="row">
              <text class="sub">第 {{ item.order_no }} 志愿</text>
              <text v-if="isWasted(item.order_no)" class="wasted-tag">本次模拟不会被检索</text>
            </view>
            <view class="row">
              <text
                v-if="item.group.allow_obey_adjustment === false"
                class="badge skip-badge"
              >
                不设专业服从
              </text>
              <text
                v-else
                class="badge"
                :class="item.obey_adjustment ? 'safe' : 'rush'"
              >
                {{ item.obey_adjustment ? '服从调剂' : '不服从调剂' }}
              </text>
              <text class="badge" :class="tone(item.gradient_tag)">
                {{ item.gradient_tag }} · {{ item.safety_factor.toFixed(2) }}
              </text>
            </view>
          </view>
          <view class="section" style="margin: 8px 0 3px" @tap="detail(item.group_id)">
            {{ item.group.school_name }} · {{ item.group.group_code }}组 ›
            <text v-if="item.group.campus" class="campus-tag">{{ item.group.campus }}</text>
            <text class="rule-tag">{{ item.group.major_rule || '分数优先' }}</text>
          </view>
          <view class="sub">
            {{ item.group.province }} · {{ item.group.city }}　最低 {{ item.group.min_score }} 分 /
            {{ fmt(item.group.min_rank) }} 名
          </view>
          <view class="major-slots-preview">
            <text class="sub" v-if="!item.selected_majors?.length">尚未选择组内专业</text>
            <view
              v-for="(mName, mIdx) in (item.selected_majors || [])"
              :key="mName"
              class="slot-pill"
            >
              <text class="slot-no">专业{{ mIdx + 1 }}</text>
              <text>{{ mName }}</text>
            </view>
          </view>
          <view v-if="item.advisor_comment" class="warning">
            规划师批注 · {{ item.advisor_comment }}
          </view>
          <view class="actions sep">
            <button class="small" :disabled="i === 0" @tap="move(i, -1)">↑</button>
            <button class="small" :disabled="i === plan.items.length - 1" @tap="move(i, 1)">↓</button>
            <button class="small" @tap="openJump(item, i)">移至第N位</button>
            <button class="small on" @tap="openMajors(item)">专业1-6与调剂</button>
            <button class="small danger" @tap="drop(item)">移除</button>
          </view>
        </view>
        <view class="disclaimer-bar">{{ DATA_DISCLAIMER }}</view>
      </template>
      <view v-else class="panel empty">
        <view>当前还没有{{viewBatch}}方案</view>
        <button class="link" @tap="openName(false)">新建{{viewBatch}}方案 ›</button>
      </view>
    </template>

    <!-- 新建/重命名弹窗 -->
    <view v-if="naming" class="overlay">
      <view class="dialog">
        <view class="title">{{ renaming ? '重命名方案' : '新建志愿方案' }}</view>
        <input
          class="field"
          v-model="name"
          maxlength="128"
          placeholder="方案名称，如普通本科批-稳妥版 / 提前批-免费医学"
        />
        <template v-if="!renaming">
          <view class="sub" style="margin-top: 8px">所属批次（按安徽 3+1+2 官方规则）</view>
          <view class="chips" style="margin: 6px 0">
            <button
              v-for="b in batchOptions"
              :key="b.value"
              class="chip"
              :class="{ on: newBatchType === b.value }"
              @tap="selectBatchType(b.value)"
            >
              {{ b.label }}
            </button>
          </view>
          <template v-if="subBatchMap[newBatchType]?.length">
            <view class="sub" style="margin-top: 6px">细分类别（提前批各类互斥，只能选一类）</view>
            <view class="chips" style="margin: 6px 0">
              <button
                v-for="sb in subBatchMap[newBatchType]"
                :key="sb"
                class="chip"
                :class="{ on: newBatchSubType === sb }"
                @tap="newBatchSubType = sb"
              >
                {{ sb }}
              </button>
            </view>
          </template>
        </template>
        <view class="actions">
          <button class="btn" @tap="naming = false">取消</button>
          <button class="primary" @tap="saveName">保存</button>
        </view>
      </view>
    </view>

    <!-- 一键生成草稿弹窗 -->
    <view v-if="filling" class="overlay">
      <view class="dialog">
        <view class="title">一键生成志愿草稿</view>
        <view class="sub" style="margin-top: 6px">填报策略</view>
        <view class="chips" style="margin: 6px 0">
          <button
            v-for="s in strategies"
            :key="s.value"
            class="chip"
            :class="{ on: fillForm.strategy === s.value }"
            @tap="fillForm.strategy = s.value"
          >
            {{ s.label }}
          </button>
        </view>
        <view class="sub">{{fillForm.replace_existing ? '重建' : '追加'}}数量（最多 {{availableSlots}} 个）</view>
        <input class="field" type="number" v-model="fillForm.target_count" />
        <view class="sub">偏好专业关键词（选填，如：计算机）</view>
        <input class="field" v-model="fillForm.keyword" placeholder="留空表示不限专业" />
        <view class="chips" style="margin: 8px 0">
          <button
            class="chip"
            :class="{ on: fillForm.replace_existing }"
            @tap="toggleReplace"
          >
            {{ fillForm.replace_existing ? '✓ 清空当前方案重建' : '追加到当前方案 · 切换为重建' }}
          </button>
        </view>
        <view class="actions">
          <button class="btn" @tap="filling = false">取消</button>
          <button class="primary" @tap="runAutoFill">开始生成</button>
        </view>
      </view>
    </view>

    <!-- 移至第 N 位弹窗 -->
    <view v-if="jumping" class="overlay">
      <view class="dialog">
        <view class="title">调整志愿序号</view>
        <view class="sub" style="margin-top: 4px">
          将「{{ jumpTarget?.group.school_name }}」移动到第几位（1–{{ plan?.items.length }}）
        </view>
        <input class="field" type="number" v-model="jumpPos" />
        <view class="actions">
          <button class="btn" @tap="jumping = false">取消</button>
          <button class="primary" @tap="confirmJump">确定移动</button>
        </view>
      </view>
    </view>

    <!-- 组内 1–6 专业志愿排序与服从调剂弹窗 -->
    <view v-if="editingMajors" class="overlay">
      <view class="dialog major-dialog">
        <view class="between">
          <view class="title">配置专业志愿（1–6）与调剂</view>
          <text class="rule-tag">{{ majorItem?.group.major_rule || '分数优先' }}</text>
        </view>
        <view class="sub" style="margin-top: 4px">
          {{ majorItem?.group.school_name }} {{ majorItem?.group.group_code }}组（已排 {{ majorDraft.selected.length }} / 6 个专业志愿）
        </view>
        <view
          v-if="majorItem?.group.major_rule === '志愿优先'"
          class="rule-hint warn"
        >
          ⚠ 该组实行「志愿优先（专业清）」，第 1 专业志愿权重最高，建议把最心仪或把握最大的专业排在第 1 位。
        </view>
        <view v-else class="rule-hint">
          该组实行「分数优先（分数清）」，进档后按投档分从高到低依次检索您的 1–6 号专业志愿。
        </view>

        <!-- 上区：已排第 1–6 专业志愿（支持上下调序） -->
        <view class="sub" style="font-weight: 600; margin-top: 8px">已排专业志愿顺序</view>
        <view v-if="!majorDraft.selected.length" class="sub" style="padding: 6px 0">
          暂未选择专业，请从下方组内专业池点选加入（最多 6 个）
        </view>
        <view v-else class="ordered-majors">
          <view
            v-for="(mName, idx) in majorDraft.selected"
            :key="mName"
            class="ordered-row"
          >
            <view class="row" style="flex: 1; min-width: 0">
              <text class="slot-no">专业{{ idx + 1 }}</text>
              <text class="ordered-name">{{ mName }}</text>
            </view>
            <view class="row">
              <button class="mini-op" :disabled="idx === 0" @tap="moveMajor(idx, -1)">↑</button>
              <button class="mini-op" :disabled="idx === majorDraft.selected.length - 1" @tap="moveMajor(idx, 1)">↓</button>
              <button class="mini-op danger" @tap="removeMajor(idx)">×</button>
            </view>
          </view>
        </view>

        <!-- 下区：组内可选专业池（展示分/位次/学费/备注） -->
        <view class="sub" style="font-weight: 600; margin-top: 10px">组内可选专业池（点击加入/取消）</view>
        <scroll-view scroll-y class="major-pool">
          <view
            v-for="m in majorItem?.group.majors_json || []"
            :key="m.name"
            class="pool-item"
            :class="{ picked: majorDraft.selected.includes(m.name) }"
            @tap="toggleMajorPick(m.name)"
          >
            <view class="between">
              <text class="pool-name">{{ m.name }}</text>
              <text v-if="majorDraft.selected.includes(m.name)" class="slot-no">
                已排专业{{ majorDraft.selected.indexOf(m.name) + 1 }}
              </text>
              <text v-else class="link">＋ 加入</text>
            </view>
            <view class="sub" style="margin-top: 2px">
              <text v-if="m.min_score">最低 {{ m.min_score }} 分</text>
              <text v-if="m.min_rank"> / 位次 {{ fmt(m.min_rank) }}</text>
              <text v-if="m.tuition != null"> · 学费 {{ fmt(m.tuition) }} 元</text>
              <text v-if="m.plan_count"> · 计划 {{ m.plan_count }} 人</text>
            </view>
            <view v-if="m.only_volunteers || m.remark" class="pool-remark">
              ⚠ {{ m.remark || '只招有专业志愿考生（不接受调剂）' }}
            </view>
          </view>
        </scroll-view>

        <!-- 底部：是否服从组内专业调剂 -->
        <view class="between sep">
          <text>是否服从组内专业调剂</text>
          <text v-if="majorItem?.group.allow_obey_adjustment === false" class="badge skip-badge">
            官方规则：本组不设专业服从
          </text>
          <button
            v-else
            class="small"
            :class="majorDraft.obey ? 'safe' : 'rush'"
            @tap="majorDraft.obey = !majorDraft.obey"
          >
            {{ majorDraft.obey ? '✓ 服从调剂（推荐）' : '✕ 不服从（高退档风险）' }}
          </button>
        </view>
        <view class="actions" style="margin-top: 12px">
          <button class="btn" @tap="editingMajors = false">取消</button>
          <button class="primary" @tap="saveMajors">保存设置</button>
        </view>
      </view>
    </view>
  </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref, reactive, computed, nextTick } from 'vue'
import { onShow, onTabItemTap } from '@dcloudio/uni-app'
import { BASE_URL, request, notice } from '../../utils/request'
import {
  state,
  loadSession,
  demoLogin,
  refreshPlans,
  DATA_DISCLAIMER,
  confirmReplace,
  selectPlan,
  detail,
  tone,
  fmt,
  goRecommend,
  goAuth
} from '../../utils/store'

const viewBatch = ref('本科批')
const batchCounts = computed(() => {
  const result = {}
  for (const item of state.plans) result[item.batch_type] = (result[item.batch_type] || 0) + 1
  return result
})
const batchPlans = computed(() => state.plans.filter(p => p.batch_type === viewBatch.value))
const plan = computed(() => state.plan?.batch_type === viewBatch.value ? state.plan : null)
async function showBatch(batch) {
  viewBatch.value = batch
  if (!plan.value && batchPlans.value.length) await selectPlan(batchPlans.value[0].id)
  restore()
}
async function enterPlans() {
  const target = state.planBatch || state.plan?.batch_type || '本科批'
  state.planBatch = ''
  await showBatch(target)
  await runTool()
}
const risk = ref(null)
const sim = ref(null)
const showFullTrace = ref(false)
const showAllWarnings = ref(false)
const mode = ref('')
const naming = ref(false)
const renaming = ref(false)
const name = ref('')
const newBatchType = ref('本科批')
const newBatchSubType = ref('')
const batchOptions = [
  { label: '普通本科批(45)', value: '本科批' },
  { label: '本科提前批(20/1)', value: '本科提前批' },
  { label: '专项计划(20)', value: '专项计划' },
  { label: '高职专科提前批(20/1)', value: '高职专科提前批' },
  { label: '普通高职专科批(45)', value: '高职专科批' }
]
const subBatchMap = {
  本科提前批: ['军事', '公安', '公费师范', '优师专项', '免费医学定向', '司法及应急消防', '农技推广人才定向', '其他类'],
  专项计划: ['国家专项', '地方专项', '高校专项'],
  高职专科提前批: ['定向培养军士', '免费医学定向', '司法', '其他类']
}

function selectBatchType(val) {
  newBatchType.value = val
  const subs = subBatchMap[val] || []
  newBatchSubType.value = subs.length ? subs[0] : ''
}

const filling = ref(false)
const fillForm = reactive({
  strategy: 'balanced',
  target_count: '20',
  keyword: '',
  replace_existing: false
})
const availableSlots = computed(() => {
  const limit = plan.value?.batch_limit || 45
  return fillForm.replace_existing ? limit : Math.max(0, limit - (plan.value?.items.length || 0))
})
function toggleReplace() {
  fillForm.replace_existing = !fillForm.replace_existing
  fillForm.target_count = String(Math.min(20, availableSlots.value))
}
const strategies = [
  { label: '冲稳保均衡', value: 'balanced' },
  { label: '冲名校优先', value: 'school_first' },
  { label: '保专业优先', value: 'major_first' },
  { label: '安徽省内优先', value: 'in_province' },
  { label: '考研/考公导向', value: 'postgrad_civil' },
  { label: '性价比/低学费', value: 'value_first' }
]

const jumping = ref(false)
const jumpTarget = ref(null)
const jumpIndex = ref(0)
const jumpPos = ref('1')

const editingMajors = ref(false)
const majorItem = ref(null)
const majorDraft = reactive({ selected: [], obey: true })

const levels = { high: '高风险', medium: '需核对', info: '提示' }
const modeLabel = computed(
  () => ({ qwen: 'Qwen AI', mock: 'Mock 演示' })[mode.value] || '已保存报告'
)
const path = () => '/plans/' + plan.value.id

function restore() {
  risk.value = null
  sim.value = null
  showFullTrace.value = false
  showAllWarnings.value = false
  const cached = uni.getStorageSync('report_mode_' + plan.value?.id)
  mode.value = cached?.report === plan.value?.ai_report ? cached?.mode : ''
}

function isWasted(orderNo) {
  return Boolean(sim.value?.wasted_slots?.includes(orderNo))
}

function showSimDisclaimer() {
  uni.showModal({
    title: '投档模拟与概率说明',
    content:
      sim.value?.disclaimer ||
      '本投档模拟基于历史录取数据与概率模型推演，仅供志愿排序与风险排查参考，不构成任何录取承诺。',
    showCancel: false,
    confirmText: '我知道了'
  })
}

async function switchTo(id) {
  await selectPlan(id)
  restore()
}

async function tryDemo() {
  await demoLogin()
  await enterPlans()
}

async function runTool() {
  const action = state.planAction
  state.planAction = ''
  if (!action) return
  if (!plan.value) return openName(false)
  if (action === 'draft') return openFill()
  if (!plan.value.items.length) return notice('请先添加志愿，再进行体检')
  await check()
  await nextTick()
  uni.pageScrollTo({ selector: '#risk-panel', duration: 250 })
}

onTabItemTap(() => { state.planAction = '' })
onShow(async () => {
  await loadSession()
  if (state.user) {
    await refreshPlans()
    await enterPlans()
  }
})

function openName(rename) {
  renaming.value = rename
  name.value = rename ? plan.value.plan_name : ''
  if (!rename) {
    selectBatchType(viewBatch.value)
    if (plan.value?.batch_sub_type) newBatchSubType.value = plan.value.batch_sub_type
  }
  naming.value = true
}

async function saveName() {
  const value = name.value.trim()
  if (!value) return notice('请输入方案名称')
  let result
  if (renaming.value) {
    result = await request(path() + '/rename', 'POST', { plan_name: value })
  } else {
    result = await request('/plans', 'POST', {
      plan_name: value,
      batch_type: newBatchType.value,
      batch_sub_type: newBatchSubType.value || null
    })
  }
  naming.value = false
  await refreshPlans(result.id)
  await showBatch(state.plan.batch_type)
}

function confirm(content) {
  return new Promise((resolve) =>
    uni.showModal({
      title: '确认操作',
      content,
      success: (r) => resolve(r.confirm),
      fail: () => resolve(false)
    })
  )
}

async function removePlan() {
  const p = plan.value
  if (await confirm('删除「' + p.plan_name + '」及其中全部志愿？')) {
    await request('/plans/' + p.id, 'DELETE')
    await refreshPlans()
    await showBatch(viewBatch.value)
  }
}

async function move(i, d) {
  const ids = plan.value.items.map((x) => x.id)
  ;[ids[i], ids[i + d]] = [ids[i + d], ids[i]]
  state.plan = await request(path() + '/reorder', 'PUT', { item_ids: ids })
  restore()
}

function openJump(item, idx) {
  jumpTarget.value = item
  jumpIndex.value = idx
  jumpPos.value = String(idx + 1)
  jumping.value = true
}

async function confirmJump() {
  const n = Number(jumpPos.value)
  const total = plan.value.items.length
  if (!Number.isInteger(n) || n < 1 || n > total) {
    return notice('请输入 1–' + total + ' 之间的序号')
  }
  const ids = plan.value.items.map((x) => x.id)
  const [moved] = ids.splice(jumpIndex.value, 1)
  ids.splice(n - 1, 0, moved)
  state.plan = await request(path() + '/reorder', 'PUT', { item_ids: ids })
  jumping.value = false
  restore()
  notice('已移至第 ' + n + ' 志愿')
}

async function autoSort() {
  if (!plan.value.items.length) return notice('方案里还没有志愿')
  state.plan = await request(path() + '/auto-sort', 'POST', undefined, '正在排序')
  restore()
  notice('已按历史位次由难到易排序')
}

function matchPlan() {
  const current = plan.value
  goRecommend('batch_type=' + encodeURIComponent(current.batch_type || '本科批') +
    '&batch_sub_type=' + encodeURIComponent(current.batch_sub_type || ''))
}

function openFill() {
  fillForm.replace_existing = false
  fillForm.target_count = String(Math.min(20, availableSlots.value))
  filling.value = true
}

async function runAutoFill() {
  const count = Number(fillForm.target_count)
  if (!availableSlots.value) return notice('当前方案已满，请新建方案或选择重建')
  if (!Number.isInteger(count) || count < 1 || count > availableSlots.value) {
    return notice('请输入 1–' + availableSlots.value + ' 之间的数量')
  }
  if (fillForm.replace_existing && !(await confirmReplace(plan.value))) return
  state.plan = await request(
    path() + '/auto-fill',
    'POST',
    {
      strategy: fillForm.strategy,
      target_count: count,
      keyword: fillForm.keyword.trim(),
      replace_existing: fillForm.replace_existing
    },
    '正在生成草稿'
  )
  filling.value = false
  restore()
  notice('已生成志愿草稿')
}

function openMajors(item) {
  majorItem.value = item
  majorDraft.selected = [...(item.selected_majors || [])]
  majorDraft.obey =
    item.group.allow_obey_adjustment === false ? false : item.obey_adjustment !== false
  editingMajors.value = true
}

function moveMajor(idx, delta) {
  const target = idx + delta
  if (target < 0 || target >= majorDraft.selected.length) return
  const arr = [...majorDraft.selected]
  ;[arr[idx], arr[target]] = [arr[target], arr[idx]]
  majorDraft.selected = arr
}

function removeMajor(idx) {
  majorDraft.selected = majorDraft.selected.filter((_, i) => i !== idx)
}

function toggleMajorPick(majorName) {
  if (majorDraft.selected.includes(majorName)) {
    majorDraft.selected = majorDraft.selected.filter((x) => x !== majorName)
  } else if (majorDraft.selected.length < 6) {
    majorDraft.selected.push(majorName)
  } else {
    notice('每个专业组最多填报 6 个专业')
  }
}

async function saveMajors() {
  state.plan = await request(
    path() + '/items/' + majorItem.value.id + '/majors',
    'POST',
    {
      selected_majors: majorDraft.selected,
      obey_adjustment: majorDraft.obey
    }
  )
  editingMajors.value = false
  restore()
  notice('已更新专业与调剂设置')
}

async function drop(item) {
  if (await confirm('从本方案移除' + item.group.school_name + '？')) {
    state.plan = await request(path() + '/items/' + item.id, 'DELETE')
    restore()
  }
}

async function runSimulate() {
  if (!plan.value.items.length) return notice('方案里还没有志愿')
  sim.value = await request(path() + '/simulate', 'POST', undefined, '正在模拟投档')
  showFullTrace.value = false
}

async function check() {
  risk.value = await request(path() + '/risk-check', 'POST', undefined, '正在体检')
  showAllWarnings.value = false
}

async function adoptSuggestedOrder() {
  if (!risk.value?.suggested_order?.length) return
  state.plan = await request(
    path() + '/reorder',
    'PUT',
    { item_ids: risk.value.suggested_order },
    '正在优化顺序'
  )
  restore()
  notice('已按建议顺序重排志愿')
}

async function diagnose() {
  const result = await request(
    path() + '/ai-diagnose',
    'POST',
    undefined,
    '正在诊断'
  )
  plan.value.ai_report = result.report
  mode.value = result.mode
  uni.setStorageSync('report_mode_' + plan.value.id, result)
}

function exportExcel() {
  const url = BASE_URL + path() + '/export'
  // #ifdef H5
  fetch(url, {
    headers: state.token ? { Authorization: 'Bearer ' + state.token } : {}
  })
    .then((r) => {
      if (!r.ok) throw new Error('导出失败')
      return r.blob()
    })
    .then((blob) => {
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob)
      a.download = (plan.value.plan_name || '志愿方案') + '-安徽志愿草表.xlsx'
      a.click()
      URL.revokeObjectURL(a.href)
      notice('已开始下载 Excel 草表')
    })
    .catch(() => notice('导出失败，请检查后端连接'))
  // #endif
  // #ifndef H5
  uni.setClipboardData({
    data: url,
    success: () => notice('已复制 Excel 导出链接，请在浏览器打开下载')
  })
  // #endif
}

function copy() {
  const p = plan.value
  uni.setClipboardData({
    data: [
      p.plan_name,
      ...p.items.map(
        (i) =>
          '第 ' +
          i.order_no +
          ' 志愿　' +
          i.group.school_code +
          ' ' +
          i.group.school_name +
          ' ' +
          i.group.group_code +
          '组　' +
          (i.obey_adjustment ? '服从调剂' : '不服从调剂') +
          '　' +
          i.gradient_tag
      )
    ].join('\n'),
    success: () => notice('志愿清单已复制'),
    fail: () => notice('复制失败，请检查剪贴板权限')
  })
}
</script>
<style scoped>
.plan-batches {display:flex;flex-wrap:wrap;gap:8px;margin:16px 0 8px}
.plan-batches .on {background:#205fe5;color:white}
.strip {
  white-space: nowrap;
  margin: 12px 0;
}
.choice {
  margin-right: 7px;
}
.meter {
  height: 7px;
  border-radius: 4px;
  background: #e6ecf4;
  margin: 11px 0;
  overflow: hidden;
}
.meter view {
  height: 100%;
  background: #2563eb;
}
.sim-prob-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}
.projected-box {
  margin-top: 10px;
  padding: 10px 12px;
  border-radius: 10px;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
}
.proj-title {
  font-size: 14px;
  font-weight: 700;
  color: #1e40af;
}
.adjust-alert {
  margin-top: 6px;
  padding: 6px 10px;
  border-radius: 8px;
  background: #fef3c7;
  color: #92400e;
  font-size: 13px;
  font-weight: 700;
}
.sim-tips {
  margin-top: 8px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #f8fafc;
}
.trace-list {
  margin-top: 8px;
}
.trace-row {
  padding: 8px 10px;
  border-radius: 8px;
  background: #f8fafc;
  margin-top: 6px;
  border-left: 3px solid #cbd5e1;
}
.trace-row.trace-hit {
  background: #ecfdf5;
  border-left-color: #10b981;
}
.trace-row.trace-skip {
  opacity: 0.55;
}
.trace-name {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}
.skip-badge {
  background: #e2e8f0;
  color: #475569;
}
.breakdown-row {
  display: flex;
  gap: 8px;
  margin: 8px 0;
}
.cat-box {
  flex: 1;
  padding: 8px;
  border-radius: 8px;
  background: #f8fafc;
  text-align: center;
}
.cat-val {
  font-size: 14px;
  font-weight: 700;
  color: #0f172a;
  margin-top: 2px;
}
.top-issues {
  margin: 8px 0;
}
.card.wasted {
  opacity: 0.52;
  background: #f8fafc;
}
.wasted-tag {
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 4px;
  background: #e2e8f0;
  color: #475569;
  margin-left: 6px;
}
.small-primary {
  padding: 6px 12px;
  font-size: 12px;
}
.rule-tag {
  font-size: 12px;
  padding: 2px 6px;
  border-radius: 4px;
  background: #eff6ff;
  color: #1d4ed8;
  margin-left: 6px;
  font-weight: 600;
}
.major-slots-preview {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 6px;
}
.slot-pill {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 7px;
  border-radius: 6px;
  background: #f1f5f9;
  font-size: 12px;
  color: #1e293b;
}
.slot-no {
  font-size: 12px;
  font-weight: 700;
  color: #2563eb;
  background: #dbeafe;
  padding: 1px 5px;
  border-radius: 4px;
  flex-shrink: 0;
}
.major-dialog {
  max-height: 86vh;
  overflow-y: auto;
}
.rule-hint {
  margin-top: 6px;
  padding: 6px 8px;
  border-radius: 6px;
  background: #f8fafc;
  color: #475569;
  font-size: 12px;
}
.rule-hint.warn {
  background: #fef3c7;
  color: #92400e;
  font-weight: 600;
}
.ordered-majors {
  margin-top: 6px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.ordered-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  padding: 6px 8px;
  border-radius: 8px;
  background: #f8fafc;
  border: 1px solid #e2e8f0;
}
.ordered-name {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
  margin-left: 6px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.mini-op {
  padding: 2px 7px;
  font-size: 12px;
  line-height: 1.4;
  border-radius: 4px;
  background: #e2e8f0;
  color: #0f172a;
}
.mini-op.danger {
  background: #fee2e2;
  color: #b91c1c;
}
.major-pool {
  max-height: 210px;
  margin-top: 6px;
}
.pool-item {
  padding: 8px 10px;
  border-radius: 8px;
  background: #ffffff;
  border: 1px solid #e2e8f0;
  margin-bottom: 6px;
}
.pool-item.picked {
  background: #eff6ff;
  border-color: #93c5fd;
}
.pool-name {
  font-size: 13px;
  font-weight: 600;
  color: #0f172a;
}
.pool-remark {
  margin-top: 3px;
  font-size: 12px;
  color: #b45309;
  font-weight: 600;
}
</style>
