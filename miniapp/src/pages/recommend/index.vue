<template>
  <view class="site-recommend">
    <SiteHeader :current="section.key" />
    <view class="page">
      <view class="track">
        <button
          v-for="s in sections"
          :key="s.key"
          class="track-btn"
          :class="{ active: s.key === section.key }"
          @tap="changeSection(s.key)"
        >
          {{ s.label }}填报
        </button>
      </view>
      <view class="between overview">
        <view class="batch-row">
          <view class="title">{{ section.label }}填报</view>
          <view class="sub">
            {{ profile.first_subject }} /
            {{ profile.reselect_subjects.join('、') }} · {{ profile.score }} 分
            · 省位次 {{ fmt(profile.rank) }} · 2025 仿真数据
          </view>
        </view>
        <button class="link" @tap="goHome">修改成绩与选科 ›</button>
      </view>
      <view class="batch-choice">
        <button
          v-for="b in section.batches"
          :key="b"
          class="btn"
          :class="{ active: b === batch }"
          @tap="switchBatch(b)"
        >
          {{ b }}
        </button>
        <button
          v-if="section.key === 'vocational'"
          class="link"
          @tap="switchBatch('高职专科提前批')"
        >
          专科提前批填报 ›
        </button>
        <view v-if="state.user" class="plan-status" @tap="goBatchPlan(batch)">
          {{
            activePlan
              ? '当前方案 · ' + activePlan.plan_name
              : '加入志愿时可切换或新建本批次方案'
          }}
          ›
        </view>
      </view>
      <view v-if="optionError" class="panel empty" @tap="loadOptions">
        筛选项暂时无法加载，点击重试
      </view>
      <BatchFilters
        v-else-if="initialized"
        :f="filters"
        :options="options"
        @change="change"
        @reset="reset"
        :total="total"
        :loading="loading"
        @results="toResults"
      />
      <view class="ranking" id="ranking">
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
              <text>{{ t === '全部' ? countTotal : counts[t] || 0 }}</text>
            </button>
          </view>
        </scroll-view>

        <picker
          :range="sortOptions"
          range-key="label"
          :value="sortIndex"
          @change="sort"
        >
          <view class="sorter">{{ sortOptions[sortIndex].label }} ▾</view>
        </picker>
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

      <view class="result-bar">
        <text class="result-count">
          {{ loading && !items.length ? '匹配中…' : '匹配 ' + total + ' 组' }}
        </text>
        <button class="link" @tap="toFilters">返回筛选 ↑</button>
        <button v-if="state.compare.length" class="small on" @tap="goCompare">
          对比 {{ state.compare.length }}
        </button>
        <button class="primary" @tap="goBatchPlan(batch)">
          志愿表
          {{
            activePlan
              ? activePlan.items.length + '/' + activePlan.batch_limit
              : ''
          }}
        </button>
      </view>

      <view class="matches">
        <view v-for="g in items" :key="g.id" class="card">
          <view @tap="detail(g.id)">
            <view class="between">
              <view class="row">
                <text class="badge" :class="tone(g.gradient_tag)">
                  {{ g.gradient_tag }}
                </text>
                <text class="gap-pill">
                  {{ gapText(g.equivalent_score_gap) }}
                </text>
              </view>
              <text
                class="prob-pill"
                :class="probTone(g.admission_probability)"
                @tap.stop="showProbDisclaimer"
              >
                参考概率 {{ g.admission_probability }}%
                <text class="info-icon">ⓘ</text>
              </text>
            </view>
            <view class="school">
              {{ g.school_name }}
              <text v-if="g.campus && g.campus !== '主校区'" class="campus-tag">
                {{ g.campus }}
              </text>
              <text v-if="g.batch && g.batch !== '本科批'" class="batch-tag">
                {{
                  g.batch_sub_type
                    ? g.batch + ' · ' + g.batch_sub_type
                    : g.batch
                }}
              </text>
              <text class="sub">{{ g.group_code }}组 ›</text>
            </view>
            <view class="sub">
              {{ g.province }} · {{ g.city }}　{{
                g.school_tags_json.join(' · ')
              }}　选科：{{ g.reselect_req }}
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
                <view class="number fee-num">
                  {{ fmtTuition(g.tuition_min, g.tuition_max) }}
                </view>
                <text class="sub">学费区间</text>
              </view>
            </view>
            <view class="majors-preview">
              <view v-if="g.hits.length" class="matched-names">
                匹配专业 · {{ g.hits.join('、') }}
              </view>
              <view v-if="g.others.length">
                <text v-if="g.hits.length" class="sub">同组其他专业 ·</text>
                <text>
                  {{
                    expanded.includes(g.id)
                      ? g.others.join('、')
                      : g.others.slice(0, 5).join('、')
                  }}
                </text>
                <text
                  v-if="g.others.length > 5"
                  class="expand"
                  @tap.stop="expand(g.id)"
                >
                  {{
                    expanded.includes(g.id)
                      ? '收起'
                      : '展开其余 ' + (g.others.length - 5) + ' 个'
                  }}
                </text>
              </view>
            </view>
            <view v-if="g.admission_modes?.length" class="sub">
              招生模式 · {{ g.admission_modes.join(' / ') }}
            </view>
            <view class="chips" style="margin-top: 6px">
              <text
                v-if="
                  g.foreign_language_limit &&
                  g.foreign_language_limit !== '不限'
                "
                class="mini-warn"
              >
                外语：{{ g.foreign_language_limit }}
              </text>
              <text v-if="g.allow_obey_adjustment === false" class="mini-warn">
                不设专业服从
              </text>
              <text v-if="g.need_political_review" class="mini-warn">
                需政审/体检
              </text>
              <text
                v-for="req in g.single_subject_reqs_json || []"
                :key="req.subject"
                class="mini-warn"
              >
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
            <button
              class="primary small-primary"
              :disabled="selected(g.id)"
              @tap="add(g.id, filters.major_names)"
            >
              {{ selected(g.id) ? '已加入' : '＋ 加入志愿表' }}
            </button>
          </view>
        </view>
      </view>
      <view v-if="loading" class="empty">正在匹配专业组…</view>
      <view v-if="loadError" class="empty" @tap="load()">
        结果加载失败，点击重试
      </view>
      <view v-else-if="!items.length && !loading" class="empty">
        暂无匹配专业组，试试减少条件或切换批次
      </view>
      <button
        v-if="!loading && items.length < total"
        class="btn"
        style="width: 100%"
        @tap="load(true)"
      >
        加载更多
      </button>

      <view class="disclaimer-bar" style="margin-top: 12px">
        ⓘ {{ disclaimer }}
      </view>

      <GroupFillModal />
    </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref, computed } from 'vue'
import BatchFilters from '../../components/BatchFilters.vue'
import { sections, sectionFor, batchUrl, filtersFor } from '../../utils/batches'
import { onShow, onLoad } from '@dcloudio/uni-app'
import GroupFillModal from '../../components/GroupFillModal.vue'
import { request } from '../../utils/request'
import {
  PROB_DISCLAIMER,
  state,
  activeProfile,
  preferences,
  goHome,
  goCompare,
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
  goBatchPlan
} from '../../utils/store'

const profile = computed(activeProfile)
const loading = ref(true)
const batch = ref('本科批')
const section = computed(() => sectionFor(batch.value))
const activePlan = computed(() =>
  state.plan?.batch_type === batch.value ? state.plan : null
)
const options = ref(null)
const initialized = ref(false)
const loadError = ref(false)
const optionError = ref(false)
const batchWarnings = ref([])
const disclaimer = ref(PROB_DISCLAIMER)

function changeSection(key) {
  if (key !== section.value.key)
    switchBatch(sections.find((s) => s.key === key).batches[0])
}
function switchBatch(value) {
  if (batch.value !== value) uni.redirectTo({ url: batchUrl(value) })
}
function toResults() {
  uni.pageScrollTo({ selector: '#ranking', duration: 220 })
}
function toFilters() {
  uni.pageScrollTo({ scrollTop: 0, duration: 220 })
}

const sortOptions = [
  { label: '最贴合位次', value: 'fit' },
  { label: '位次从高到低', value: 'min_rank' },
  { label: '招生人数多', value: 'plan_count' }
]

function defaults() {
  return {
    keyword: '',
    exclude_keyword: '',
    batch_sub_type: '',
    region: '',
    locations: [],
    school_types: [],
    school_levels: [],
    admission_modes: [],
    major_names: [],
    max_tuition: null,
    exclude_risk_tags: [],
    macro_gradient: '全部',
    sort_by: 'fit'
  }
}
const filters = ref(defaults())
const sortIndex = computed(() =>
  sortOptions.findIndex((o) => o.value === filters.value.sort_by)
)
function sort(e) {
  change({ sort_by: sortOptions[e.detail.value].value })
}
const items = ref([])
const expanded = ref([])
function expand(id) {
  expanded.value = expanded.value.includes(id)
    ? expanded.value.filter((x) => x !== id)
    : [...expanded.value, id]
}
function withMatches(group) {
  const names = group.majors_json.map((m) => m.name)
  const chosen = filters.value.major_names
  return {
    ...group,
    hits: chosen.filter((name) => names.includes(name)),
    others: names.filter((name) => !chosen.includes(name))
  }
}
const counts = ref({})
const countTotal = computed(() =>
  Object.values(counts.value).reduce((n, val) => n + val, 0)
)
const total = ref(0)
let revision = 0
let page = 1
const initial = {}
onLoad((params) => {
  for (const key of [
    'keyword',
    'macro_gradient',
    'batch_type',
    'batch_sub_type'
  ]) {
    if (!params[key]) continue
    let value = params[key]
    try {
      value = decodeURIComponent(value)
    } catch {
      /* literal percent sign */
    }
    if (key === 'batch_type') {
      if (sectionFor(value).batches.includes(value)) batch.value = value
    } else if (
      key !== 'macro_gradient' ||
      ['全部', '难冲', '冲', '稳', '保', '超保'].includes(value)
    ) {
      initial[key] = value
    }
  }
  uni.setNavigationBarTitle({ title: section.value.label + '填报' })
})

let optionRevision = 0
async function loadOptions() {
  const token = ++optionRevision
  optionError.value = false
  const u = profile.value
  const query = [
    'year=' + u.year,
    'first_subject=' + encodeURIComponent(u.first_subject),
    'batch_type=' + encodeURIComponent(batch.value),
    ...u.reselect_subjects.map(
      (s) => 'reselect_subjects=' + encodeURIComponent(s)
    )
  ]
  const data = await request(
    '/filters?' + query.join('&'),
    'GET',
    undefined,
    ''
  ).catch(() => null)
  if (token !== optionRevision) return
  options.value = data
  optionError.value = !data
}

async function load(more = false) {
  loadError.value = false
  const user = activeProfile()
  const {
    first_subject: subject,
    reselect_subjects: electives,
    rank,
    year
  } = user
  const token = ++revision
  const next = more ? page + 1 : 1
  if (!more) {
    expanded.value = []
    items.value = []
    total.value = 0
    counts.value = {}
    batchWarnings.value = []
  }
  loading.value = true
  const result = await request(
    '/recommend',
    'POST',
    {
      ...filters.value,
      batch_type: batch.value,
      year,
      first_subject: subject,
      reselect_subjects: electives,
      rank,
      page: next,
      page_size: 12
    },
    more ? '加载更多' : ''
  )
    .catch(() => null)
    .finally(() => {
      if (token === revision) loading.value = false
    })
  if (token !== revision) return
  if (!result) {
    loadError.value = true
    return
  }
  page = next
  const groups = result.items.map(withMatches)
  items.value = more ? [...items.value, ...groups] : groups
  total.value = result.total
  counts.value = result.gradient_counts
  batchWarnings.value = result.batch_warnings || []
  if (result.disclaimer) disclaimer.value = result.disclaimer
}

function change(values) {
  if (values.admission_modes) filters.value.batch_sub_type = ''
  Object.assign(filters.value, values)
  load()
}

function setFilter(key, value) {
  change({ [key]: value })
}
function reset() {
  change(defaults())
}

onShow(async () => {
  const user = await loadSession()
  if (!initialized.value) {
    const base = { ...defaults(), ...preferences(profile.value) }
    filters.value = filtersFor(profile.value, batch.value, base)
    if (initial.keyword || initial.macro_gradient || initial.batch_sub_type) {
      Object.assign(filters.value, base, initial)
    }
    initialized.value = true
  }
  await Promise.all([
    loadOptions(),
    load(),
    ...(user ? [refreshPlans(), refreshFavorites()] : [])
  ])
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
.result-bar {
  position: sticky;
  top: var(--window-top, 0px);
  z-index: 4;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 7px;
  padding: 10px 0;
  background: #f4f7fb;
}
.result-count {
  margin-right: auto;
  font-size: 18px;
  font-weight: 700;
}
@media (max-width: 979px) {
  .tabs {
    display: flex;
    width: 100%;
  }
  .tab {
    min-width: 0;
    line-height: 1.45;
    padding: 5px 0;
  }
  .tab text {
    display: block;
    margin: 0;
  }
  .result-bar {
    gap: 4px;
    margin: 0 -6px;
  }
  .result-count {
    font-size: 14px;
  }
  .result-bar button {
    min-height: 36px;
    padding: 6px;
    font-size: 12px;
  }
  .overview .link {
    flex-shrink: 0;
  }
}
.overview {
  margin-bottom: 16px;
}
@media (min-width: 980px) {
  .matches {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px;
  }
  .matches .card {
    display: flex;
    flex-direction: column;
    justify-content: space-between;
    margin: 0;
    cursor: pointer;
  }
  .matches .card:hover {
    border-color: #92b9ff;
  }
  .tab {
    font-size: 17px;
    line-height: 46px;
  }
  .school {
    font-size: 20px;
  }
  .small-primary {
    font-size: 14px;
    padding: 8px 16px;
  }
}
.track {
  display: none;
}
.batch-row,
.batch-choice,
.ranking {
  display: flex;
  align-items: center;
  gap: 14px;
}
.batch-choice {
  gap: 8px;
  margin-bottom: 14px;
}
.batch-choice .btn {
  min-height: 38px;
  border-radius: 8px;
  font-size: 15px;
  padding: 8px 22px;
  background: white;
  color: #40536a;
}
.batch-choice .active,
.track-btn.active {
  background: #215feb;
  color: white;
  font-weight: 600;
}
.plan-status {
  margin-left: auto;
  cursor: pointer;
  color: #245bb3;
  font-size: 13px;
}
.ranking {
  background: white;
  border-radius: 12px;
  padding: 0 18px;
  margin-top: 15px;
  border: 1px solid #e6edf7;
}
.tabs-scroll {
  flex: 1;
  min-width: 0;
  border: none;
  margin: 0;
}
.sorter {
  padding: 8px 16px;
  color: #425879;
  cursor: pointer;
  border-left: 1px solid #e3eaf5;
}
.matched-names {
  background: #edf5ff;
  color: #1559c7;
  font-weight: 650;
  padding: 6px 10px;
  border-radius: 6px;
  margin-bottom: 6px;
}
.expand {
  color: #1c61dd;
  cursor: pointer;
  margin-left: 6px;
  white-space: nowrap;
}
.majors-preview {
  margin-bottom: 6px;
}
@media (max-width: 979px) {
  .track {
    display: flex;
    background: #e5edf9;
    border-radius: 10px;
    padding: 3px;
    margin-bottom: 16px;
  }
  .track-btn {
    flex: 1;
    min-width: 0;
    font-size: 14px;
    margin: 0;
    padding: 4px 0;
    line-height: 32px;
    background: transparent;
    color: #405372;
    border-radius: 8px;
  }
  .track-btn:after {
    border: none;
  }
  .batch-row .title {
    display: none;
  }
  .overview {
    gap: 4px;
    margin-bottom: 8px;
  }
  .batch-choice {
    flex-wrap: wrap;
    margin-bottom: 10px;
  }
  .batch-choice .btn {
    font-size: 13px;
    padding: 6px 12px;
    min-height: 34px;
  }
  .plan-status {
    width: 100%;
  }
  .ranking {
    flex-wrap: wrap;
    padding: 4px 8px;
    gap: 0;
  }
  .tabs-scroll {
    flex-basis: 100%;
  }
  .sorter {
    font-size: 12px;
    border: 0;
    padding: 6px;
  }
}
</style>
