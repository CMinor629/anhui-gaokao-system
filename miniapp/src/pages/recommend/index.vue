<template>
  <view class="page">
    <view class="panel">
      <scroll-view scroll-x class="tabs-scroll">
        <view class="tabs">
          <button
            v-for="t in ['全部', '难冲', '冲', '稳', '保', '超保']"
            :key="t"
            class="tab"
            :class="{ current: filters.macro_gradient === t }"
            @tap="setFilter('macro_gradient', t)"
          >
            {{ t }}
            <text v-if="t !== '全部'">{{ counts[t] || 0 }}</text>
          </button>
        </view>
      </scroll-view>

      <input
        class="field"
        v-model="filters.keyword"
        placeholder="搜索院校名称或目标专业（如：计算机 / 合工大）"
        confirm-type="search"
        @input="later"
        @confirm="load()"
      />

      <view class="filter">
        <text class="sub">批次</text>
        <view class="chips">
          <button
            v-for="b in batchOptions"
            :key="b.value"
            class="chip"
            :class="{ on: filters.batch_type === b.value }"
            @tap="setFilter('batch_type', b.value)"
          >
            {{ b.label }}
          </button>
        </view>
      </view>

      <view class="filter">
        <text class="sub">区域</text>
        <view class="chips">
          <button
            v-for="r in ['', '安徽省内', '长三角']"
            :key="r"
            class="chip"
            :class="{ on: filters.region === r }"
            @tap="setFilter('region', r)"
          >
            {{ r || '全国' }}
          </button>
        </view>
      </view>

      <view class="filter">
        <text class="sub">排序</text>
        <view class="chips">
          <button
            v-for="s in sortOptions"
            :key="s.value"
            class="chip"
            :class="{ on: filters.sort_by === s.value }"
            @tap="setFilter('sort_by', s.value)"
          >
            {{ s.label }}
          </button>
          <button class="chip on" @tap="showMore = !showMore">
            {{ showMore ? '收起高级筛选 ▲' : '更多筛选 ▼' }}
          </button>
        </view>
      </view>

      <template v-if="showMore">
        <input
          class="field"
          v-model="filters.exclude_keyword"
          placeholder="排除不喜欢的专业词（如：护理 农学）"
          @input="later"
          @confirm="load()"
        />

        <view class="filter">
          <text class="sub">城市</text>
          <view class="chips">
            <button
              class="chip"
              :class="{ on: filters.city === '' }"
              @tap="setFilter('city', '')"
            >
              全部
            </button>
            <button
              v-for="c in cityOptions"
              :key="c"
              class="chip"
              :class="{ on: filters.city === c }"
              @tap="setFilter('city', c)"
            >
              {{ c }}
            </button>
          </view>
        </view>

        <view class="filter">
          <text class="sub">层次</text>
          <view class="chips">
            <button
              class="chip"
              :class="{ on: filters.school_tag === '' }"
              @tap="setFilter('school_tag', '')"
            >
              全部
            </button>
            <button
              v-for="t in tagOptions"
              :key="t"
              class="chip"
              :class="{ on: filters.school_tag === t }"
              @tap="setFilter('school_tag', t)"
            >
              {{ t }}
            </button>
          </view>
        </view>

        <view class="filter">
          <text class="sub">学费</text>
          <view class="chips">
            <button
              v-for="b in tuitionOptions"
              :key="String(b.value)"
              class="chip"
              :class="{ on: filters.max_tuition === b.value }"
              @tap="setFilter('max_tuition', b.value)"
            >
              {{ b.label }}
            </button>
          </view>
        </view>

        <view class="filter">
          <text class="sub">避坑</text>
          <view class="chips">
            <button
              v-for="r in riskOptions"
              :key="r"
              class="chip"
              :class="{ on: filters.exclude_risk_tags.includes(r) }"
              @tap="toggleRisk(r)"
            >
              不含{{ r }}
            </button>
          </view>
        </view>
      </template>
    </view>

    <!-- 批次线预警横幅 -->
    <view
      v-for="(w, idx) in batchWarnings"
      :key="idx"
      class="warning"
      :class="w.level"
      style="border-radius: 10px; margin-bottom: 10px"
    >
      <text>{{ w.message }}</text>
    </view>

    <view class="between section">
      <text>
        匹配专业组
        <text class="sub">{{ total }} 组</text>
      </text>
      <button class="link" @tap="reset">重置筛选</button>
    </view>

    <view v-for="g in items" :key="g.id" class="card">
      <view @tap="detail(g.id)">
        <view class="between">
          <view class="row">
            <text class="badge" :class="tone(g.gradient_tag)">{{ g.gradient_tag }}</text>
            <text class="gap-pill">{{ gapText(g.equivalent_score_gap) }}</text>
          </view>
          <text
            class="prob-pill"
            :class="probTone(g.admission_probability)"
            @tap.stop="showProbDisclaimer"
          >
            参考概率 {{ g.admission_probability }}% <text class="info-icon">ⓘ</text>
          </text>
        </view>
        <view class="school">
          {{ g.school_name }}
          <text v-if="g.campus && g.campus !== '主校区'" class="campus-tag">{{ g.campus }}</text>
          <text v-if="g.batch && g.batch !== '本科批'" class="batch-tag">
            {{ g.batch_sub_type ? '提前批-' + g.batch_sub_type : g.batch }}
          </text>
          <text class="sub"> {{ g.group_code }}组 ›</text>
        </view>
        <view class="sub">
          {{ g.province }} · {{ g.city }}　{{ g.school_tags_json.join(' · ') }}　选科：{{ g.reselect_req }}
        </view>
        <view class="facts">
          <view class="fact">
            <view class="number">{{ g.min_score }}</view>
            <text class="sub">2025最低分</text>
          </view>
          <view class="fact">
            <view class="number">{{ fmt(g.min_rank) }}</view>
            <text class="sub">最低位次</text>
          </view>
          <view class="fact">
            <view class="number">{{ g.plan_count }}</view>
            <text class="sub">招生计划</text>
          </view>
          <view class="fact">
            <view class="number fee-num">{{ fmtTuition(g.tuition_min, g.tuition_max) }}</view>
            <text class="sub">学费区间</text>
          </view>
        </view>
        <view class="majors-preview">{{ g.majors_json.map((m) => m.name).join('、') }}</view>
        <view class="chips" style="margin-top: 6px">
          <text v-if="g.foreign_language_limit && g.foreign_language_limit !== '不限'" class="mini-warn">
            外语：{{ g.foreign_language_limit }}
          </text>
          <text v-if="g.allow_obey_adjustment === false" class="mini-warn">
            不设专业服从
          </text>
          <text v-if="g.need_political_review" class="mini-warn">
            需政审/体检
          </text>
          <text v-for="req in (g.single_subject_reqs_json || [])" :key="req.subject" class="mini-warn">
            {{ req.subject }}≥{{ req.min_score }}
          </text>
        </view>
        <view v-if="g.risk_tags_json.length" class="warning medium">
          {{ g.risk_tags_json.join(' · ') }}
        </view>
        <view v-if="g.advisor_note" class="sub">{{ g.advisor_note }}</view>
      </view>
      <view class="actions sep">
        <button class="small" @tap="toggleFavorite(g.id)">
          {{ isFavorited(g.id) ? '★ 已收藏' : '☆ 收藏' }}
        </button>
        <button class="small" @tap="toggle(g.id)">
          {{ state.compare.includes(g.id) ? '✓ 已对比' : '对比' }}
        </button>
        <button class="primary small-primary" :disabled="selected(g.id)" @tap="add(g.id)">
          {{ selected(g.id) ? '已加入' : '＋ 加入志愿表' }}
        </button>
      </view>
    </view>

    <view v-if="!items.length" class="empty">暂无匹配专业组，请放宽筛选条件</view>
    <button v-if="items.length < total" class="btn" style="width: 100%" @tap="load(true)">
      加载更多
    </button>

    <view class="disclaimer-bar" style="margin-top: 12px">
      ⓘ {{ disclaimer }}
    </view>

    <button class="float primary" @tap="goPlan">
      志愿表 {{ state.plan?.items.length || 0 }}/{{ state.plan?.batch_limit || 45 }}
    </button>
    <GroupFillModal />
  </view>
</template>
<script setup>
import { ref, reactive } from 'vue'
import { onShow } from '@dcloudio/uni-app'
import GroupFillModal from '../../components/GroupFillModal.vue'
import { request } from '../../utils/request'
import {
  PROB_DISCLAIMER,
  state,
  loadSession,
  refreshPlans,
  refreshFavorites,
  isFavorited,
  toggleFavorite,
  selected,
  add,
  toggle,
  detail,
  tone,
  probTone,
  gapText,
  fmtTuition,
  showProbDisclaimer,
  fmt,
  goPlan
} from '../../utils/store'

const showMore = ref(false)
const cityOptions = ref([])
const tagOptions = ref([])
const riskOptions = ref([])
const batchWarnings = ref([])
const disclaimer = ref(PROB_DISCLAIMER)

const batchOptions = [
  { label: '全部批次', value: '' },
  { label: '普通本科批', value: '本科批' },
  { label: '本科提前批', value: '本科提前批' },
  { label: '专项计划', value: '专项计划' },
  { label: '专科提前批', value: '高职专科提前批' },
  { label: '高职专科批', value: '高职专科批' }
]
const tuitionOptions = [
  { label: '不限', value: null },
  { label: '≤8000', value: 8000 },
  { label: '≤15000', value: 15000 },
  { label: '≤30000', value: 30000 }
]
const sortOptions = [
  { label: '最贴合位次', value: 'fit' },
  { label: '位次从高到低', value: 'min_rank' },
  { label: '招生人数多', value: 'plan_count' }
]

const defaults = {
  batch_type: '',
  keyword: '',
  exclude_keyword: '',
  region: '',
  city: '',
  school_tag: '',
  max_tuition: null,
  exclude_risk_tags: [],
  macro_gradient: '全部',
  sort_by: 'fit'
}
const filters = reactive({ ...defaults, exclude_risk_tags: [] })
const items = ref([])
const counts = ref({})
const total = ref(0)
let revision = 0
let page = 1
let timer

async function loadFilterOptions(subject) {
  const opts = await request(
    '/filters?year=2025&first_subject=' + encodeURIComponent(subject),
    'GET',
    undefined,
    ''
  )
  cityOptions.value = (opts.cities || []).slice(0, 10)
  tagOptions.value = opts.school_tags || []
  riskOptions.value = (opts.risk_tags || []).slice(0, 8)
}

async function load(more = false) {
  clearTimeout(timer)
  const user = state.user
  const subject = user?.first_subject || '物理'
  const electives = user?.reselect_subjects || ['化学', '生物']
  const rank = user?.rank || 26000
  const year = user?.year || 2025
  const token = ++revision
  const next = more ? page + 1 : 1
  const result = await request(
    '/recommend',
    'POST',
    {
      ...filters,
      year,
      first_subject: subject,
      reselect_subjects: electives,
      rank,
      page: next,
      page_size: 12
    },
    more ? '加载更多' : ''
  )
  if (token !== revision) return
  page = next
  items.value = more ? [...items.value, ...result.items] : result.items
  total.value = result.total
  counts.value = result.gradient_counts
  batchWarnings.value = result.batch_warnings || []
  if (result.disclaimer) disclaimer.value = result.disclaimer
}

function setFilter(k, v) {
  filters[k] = v
  load()
}

function toggleRisk(tag) {
  if (filters.exclude_risk_tags.includes(tag)) {
    filters.exclude_risk_tags = filters.exclude_risk_tags.filter((x) => x !== tag)
  } else {
    filters.exclude_risk_tags = [...filters.exclude_risk_tags, tag]
  }
  load()
}

function later() {
  clearTimeout(timer)
  timer = setTimeout(() => load(), 300)
}

function reset() {
  Object.assign(filters, { ...defaults, exclude_risk_tags: [] })
  load()
}

onShow(async () => {
  const user = await loadSession()
  if (user) {
    if (user.preferred_region && !filters.region) filters.region = user.preferred_region
    if (user.budget_max && filters.max_tuition === null) filters.max_tuition = user.budget_max
    if (user.health_limits?.length && !filters.exclude_risk_tags.length) {
      filters.exclude_risk_tags = [...user.health_limits]
    }
    await Promise.all([refreshPlans(), refreshFavorites()])
  }
  await loadFilterOptions(user?.first_subject || '物理')
  await load()
})
</script>
<style scoped>
.tabs-scroll {
  white-space: nowrap;
  border-bottom: 1px solid #e5eaf1;
  margin-bottom: 10px;
}
.tabs {
  display: inline-flex;
  min-width: 100%;
}
.tab {
  flex: 1;
  min-width: 62px;
  background: transparent;
  border-radius: 0;
  color: #617289;
  font-size: 13px;
  line-height: 36px;
  padding: 0 6px;
}
.tab:after {
  border: none;
}
.tab text {
  font-size: 12px;
  margin-left: 2px;
}
.current {
  color: #2563eb;
  font-weight: 700;
  border-bottom: 2px solid #2563eb;
}
.filter {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
.filter > .sub {
  flex-shrink: 0;
  padding-top: 4px;
}
.school {
  font-size: 17px;
  font-weight: 700;
  margin: 6px 0 3px;
}
.fee-num {
  font-size: 14px !important;
}
.majors-preview {
  font-size: 13px;
  color: #334155;
  line-height: 1.5;
}
.mini-warn {
  font-size: 12px;
  background: #fef2f2;
  color: #b91c1c;
  padding: 2px 6px;
  border-radius: 4px;
}
.small-primary {
  padding: 5px 10px;
  font-size: 12px;
}
.float {
  position: fixed;
  right: max(14px, calc((100vw - 430px) / 2 + 14px));
  bottom: calc(var(--window-bottom, 0px) + 14px);
  border-radius: 22px;
  box-shadow: 0 3px 12px #183a6740;
  z-index: 5;
}
</style>
