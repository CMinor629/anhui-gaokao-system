<template>
  <view class="site-detail">
    <SiteHeader current="detail" />
  <view class="page" v-if="g">
    <view class="panel">
      <view class="between">
        <view class="sub">
          {{ g.province }} · {{ g.city }}　{{ g.school_tags_json.join(' · ') }}
        </view>
        <text v-if="g.batch" class="batch-tag">
          {{ g.batch_sub_type ? g.batch + '-' + g.batch_sub_type : g.batch }}
        </text>
      </view>
      <view class="title" style="margin-top: 4px">
        {{ g.school_name }}
        <text v-if="g.campus && g.campus !== '主校区'" class="campus-tag">{{ g.campus }}</text>
      </view>
      <view>{{ g.year }} 年 · {{ g.group_code }} 专业组 · {{ g.major_rule || '分数优先' }}</view>
      <view class="sub">
        院校代码 {{ g.school_code }}　选科 {{ g.first_subject }} / {{ g.reselect_req }}
        <text v-if="g.reselect_req_type === 'or'">（任选一科）</text>
      </view>
      <view class="facts">
        <view class="fact">
          <view class="number">{{ g.min_score }}</view>
          <text class="sub">最低分</text>
        </view>
        <view class="fact">
          <view class="number">{{ fmt(g.min_rank) }}</view>
          <text class="sub">最低位次</text>
        </view>
        <view class="fact">
          <view class="number">{{ g.plan_count }}</view>
          <text class="sub">计划数</text>
        </view>
        <view class="fact">
          <view class="number fee-num">{{ fmtTuition(g.tuition_min, g.tuition_max) }}</view>
          <text class="sub">学费区间</text>
        </view>
      </view>
      <view class="chips">
        <text v-if="g.allow_obey_adjustment === false" class="mini-warn">该定向组不设专业服从</text>
        <text v-if="g.foreign_language_limit && g.foreign_language_limit !== '不限'" class="mini-warn">
          外语要求：{{ g.foreign_language_limit }}
        </text>
        <text v-if="g.need_political_review" class="mini-warn">需政审/军检/面试</text>
        <text v-for="req in (g.single_subject_reqs_json || [])" :key="req.subject" class="mini-warn">
          单科：{{ req.subject }}≥{{ req.min_score }}分
        </text>
      </view>
    </view>

    <!-- 专业级录取分 + 调剂风险测算（P0-1 / P2-七） -->
    <view class="panel">
      <view class="between">
        <view class="title" style="font-size: 16px">组内专业录取分与调剂测算</view>
        <text v-if="majorSpread > 0" class="gap-pill">组内级差 {{ majorSpread }} 分</text>
      </view>
      <view class="sub" style="margin: 4px 0 8px">
        点击勾选最多 6 个心仪专业，测算进档后录到目标专业的概率及调剂风险
      </view>

      <view v-if="chance" class="chance-box" :class="'risk-' + chance.adjustment_risk">
        <view class="between">
          <view class="row">
            <text class="badge" :class="riskBadgeClass(chance.adjustment_risk)">
              {{ riskLabel(chance.adjustment_risk) }}
            </text>
            <text
              class="prob-pill"
              :class="probTone(chance.group_admit_probability)"
              @tap="showProbDisclaimer"
            >
              进档参考概率 {{ chance.group_admit_probability }}% <text class="info-icon">ⓘ</text>
            </text>
          </view>
        </view>
        <view class="sub" style="margin-top: 6px; color: #334155">{{ chance.suggestion }}</view>
        <view class="sub" style="margin-top: 4px">
          最可能调剂去向（组内最低分专业）：<text class="number">{{ chance.worst_case_major }}</text>
        </view>
      </view>

      <view
        v-for="m in g.majors_json"
        :key="m.name"
        class="major-row sep"
        :class="{ picked: pickedMajors.includes(m.name) }"
        @tap="toggleMajor(m.name)"
      >
        <view class="between">
          <view class="row">
            <text class="pick-dot">{{ pickedMajors.includes(m.name) ? '✓' : '○' }}</text>
            <text class="major-name">{{ m.name }}</text>
            <text v-if="m.is_hot" class="hot-tag">热门</text>
          </view>
          <text
            v-if="chanceMap[m.name]"
            class="prob-pill"
            :class="probTone(chanceMap[m.name].admit_probability)"
            @tap.stop="showProbDisclaimer"
          >
            {{ chanceMap[m.name].admit_probability }}% ⓘ
          </text>
        </view>
        <view class="between sub" style="margin-top: 4px">
          <text>
            2025最低 {{ m.min_score || g.min_score }} 分 / {{ fmt(m.min_rank || g.min_rank) }} 名
            <text v-if="m.plan_count"> · 招 {{ m.plan_count }} 人</text>
          </text>
          <text>{{ fmt(m.tuition) }} 元/年</text>
        </view>
        <view v-if="chanceMap[m.name]" class="sub" style="margin-top: 2px">
          与你的等效分差：{{ chanceMap[m.name].score_gap >= 0 ? '+' : '' }}{{ chanceMap[m.name].score_gap }} 分
        </view>
      </view>

      <view class="actions" style="margin-top: 10px">
        <text class="sub">已选 {{ pickedMajors.length }}/6 个专业</text>
        <button class="primary small-primary" @tap="runMajorChance">重新测算调剂风险</button>
      </view>
    </view>

    <!-- 历年投档走势（区分可比与不可比老高考年份） -->
    <view class="panel">
      <view class="title" style="font-size: 16px">历年投档走势</view>
      <view class="sub">仅 2024/2025 同为新高考 3+1+2 口径可直接比较；位次条越长门槛越高</view>
      <view
        v-for="h in g.history_ranks_json"
        :key="h.year"
        class="sep"
        :class="{ noncomp: h.comparable === false }"
      >
        <view class="between">
          <text class="number">{{ h.year }} 年</text>
          <text v-if="h.comparable === false" class="noncomp-tag">
            {{ h.exam_mode || '老高考口径' }} · 不可直接比较
          </text>
          <text v-else class="sub">{{ h.exam_mode || '新高考3+1+2' }}</text>
        </view>
        <view class="between">
          <text>最低分</text>
          <text>{{ h.min_score }} 分</text>
        </view>
        <view class="track">
          <view :style="{ width: scoreWidth(h.min_score) }" />
        </view>
        <view class="between">
          <text>最低位次</text>
          <text>{{ fmt(h.min_rank) }} 名</text>
        </view>
        <view class="track rank">
          <view :style="{ width: rankWidth(h.min_rank) }" />
        </view>
      </view>
    </view>

    <view class="panel">
      <view class="title" style="font-size: 16px">报考限制与数据溯源</view>
      <view v-if="g.physical_exam_reqs_json?.length" class="warning high" style="margin-top: 8px">
        体检受限：{{ g.physical_exam_reqs_json.map((x) => x.label).join('；') }}
      </view>
      <view style="margin-top: 6px">{{ g.risk_tags_json.join(' · ') || '暂无风险标签' }}</view>
      <view class="sub" style="margin-top: 4px">{{ g.advisor_note || '暂无规划师备注' }}</view>
      <view class="sub sep">
        数据来源：{{ g.data_source || '安徽省教育招生考试院（仿真）' }}
        <text v-if="g.data_updated_at"> · 更新于 {{ String(g.data_updated_at).slice(0, 10) }}</text>
      </view>
      <view v-if="g.is_mock !== false" class="disclaimer-bar" style="margin-top: 8px; margin-bottom: 0">
        ⓘ {{ DATA_DISCLAIMER }}
      </view>
    </view>

    <view class="fixed between">
      <button class="btn" @tap="toggleFavorite(g.id)">
        {{ isFavorited(g.id) ? '★ 已收藏' : '☆ 收藏' }}
      </button>
      <button class="btn" @tap="toggle(g.id)">
        {{ state.compare.includes(g.id) ? '取消对比' : '加入对比' }}
      </button>
      <button class="primary" :disabled="selected(g.id)" @tap="add(g.id, pickedMajors)">
        {{ selected(g.id) ? '已加入' : '选专业加入志愿表' }}
      </button>
    </view>
    <GroupFillModal />
  </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref, computed } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import GroupFillModal from '../../components/GroupFillModal.vue'
import { request, notice } from '../../utils/request'
import {
  DATA_DISCLAIMER,
  state,
  activeProfile, loadSession,
  refreshPlans,
  refreshFavorites,
  isFavorited,
  toggleFavorite,
  selected,
  toggle,
  add,
  probTone,
  fmtTuition,
  showProbDisclaimer,
  fmt
} from '../../utils/store'

const g = ref(null)
const pickedMajors = ref([])
const chance = ref(null)

const majorSpread = computed(() => {
  const scores = (g.value?.majors_json || []).map((m) => m.min_score).filter((x) => typeof x === 'number')
  if (scores.length < 2) return 0
  return Math.max(...scores) - Math.min(...scores)
})

const chanceMap = computed(() => {
  const map = {}
  for (const item of chance.value?.majors || []) {
    map[item.name] = item
  }
  return map
})

function riskLabel(r) {
  return r === 'high' ? '高调剂风险' : r === 'medium' ? '中调剂风险' : '低调剂风险'
}
function riskBadgeClass(r) {
  return r === 'high' ? 'rush' : r === 'medium' ? 'steady' : 'safe'
}

function toggleMajor(name) {
  if (pickedMajors.value.includes(name)) {
    pickedMajors.value = pickedMajors.value.filter((x) => x !== name)
  } else if (pickedMajors.value.length < 6) {
    pickedMajors.value = [...pickedMajors.value, name]
  } else {
    notice('每个专业组最多勾选 6 个专业志愿')
  }
}

async function runMajorChance() {
  if (!g.value) return
  const user = activeProfile()
  const rank = user?.rank || 26000
  const subject = user?.first_subject || g.value.first_subject
  const year = user?.year || g.value.year || 2025
  chance.value = await request(
    `/groups/${g.value.id}/major-chance`,
    'POST',
    {
      rank,
      first_subject: subject,
      selected_majors: pickedMajors.value,
      year
    },
    '',
    { silent: true }
  ).catch(() => null)
}

function scoreWidth(score) {
  const list = (g.value?.history_ranks_json || []).map((x) => x.min_score)
  const low = Math.min(...list) - 10
  const high = Math.max(...list) + 2
  const pct = ((score - low) / Math.max(1, high - low)) * 100
  return Math.max(12, Math.min(100, Math.round(pct))) + '%'
}

function rankWidth(rank) {
  const list = (g.value?.history_ranks_json || []).map((x) => x.min_rank)
  const best = Math.min(...list)
  const worst = Math.max(...list)
  if (best === worst) return '70%'
  const margin = Math.max(10, Math.round((worst - best) * 0.25))
  const low = Math.max(1, best - margin)
  const high = worst + margin
  const pct = ((high - rank) / Math.max(1, high - low)) * 100
  return Math.max(15, Math.min(100, Math.round(pct))) + '%'
}

onLoad(async (q) => {
  g.value = await request('/groups/' + Number(q.id))
  pickedMajors.value = (g.value.majors_json || []).slice(0, 6).map((m) => m.name)
  await loadSession()
  if (state.user) await Promise.all([refreshPlans(), refreshFavorites()])
  await runMajorChance()
})
</script>
<style scoped>
.fee-num {
  font-size: 14px !important;
}
.mini-warn {
  font-size: 12px;
  background: #fef2f2;
  color: #b91c1c;
  padding: 2px 6px;
  border-radius: 4px;
}
.chance-box {
  padding: 10px 12px;
  border-radius: 10px;
  margin-bottom: 10px;
  background: #f8fafc;
  border-left: 3px solid #2563eb;
}
.risk-high {
  background: #fff2f2;
  border-left-color: #ef4444;
}
.risk-medium {
  background: #fff8e9;
  border-left-color: #d99538;
}
.risk-low {
  background: #ecfdf5;
  border-left-color: #10b981;
}
.major-row {
  padding: 8px 6px;
  border-radius: 8px;
}
.major-row.picked {
  background: #f0f6ff;
}
.pick-dot {
  color: #2563eb;
  font-weight: 700;
}
.major-name {
  font-weight: 600;
}
.hot-tag {
  font-size: 12px;
  background: #fee2e2;
  color: #dc2626;
  padding: 1px 5px;
  border-radius: 4px;
}
.small-primary {
  padding: 5px 10px;
  font-size: 12px;
}
.noncomp {
  opacity: 0.55;
}
.noncomp-tag {
  font-size: 12px;
  background: #e2e8f0;
  color: #475569;
  padding: 2px 6px;
  border-radius: 4px;
}
.track {
  height: 6px;
  border-radius: 3px;
  background: #eef2f8;
  margin: 4px 0 9px;
  overflow: hidden;
}
.track view {
  height: 100%;
  background: #2563eb;
}
.rank view {
  background: #0d9488;
}
</style>
