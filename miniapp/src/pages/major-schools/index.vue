<template>
  <view class="site-major-schools">
    <SiteHeader current="major-schools" />
  <view class="page">
    <view class="panel">
      <view class="between">
        <view>
          <view class="title">{{ majorName }}</view>
          <view class="sub">{{activeProfile().first_subject}} / {{activeProfile().reselect_subjects.join('、')}} · {{activeProfile().score}} 分 · 仿真数据</view>
          <view class="sub">
            {{ category }} · 共 {{ total }} 个开设专业组（其中 {{ eligibleCount }} 组符合当前选科）
          </view>
        </view>
        <button class="small" :class="{ on: onlyEligible }" @tap="toggleEligible">
          {{ onlyEligible ? '✓ 仅看可报' : '只看符合选科' }}
        </button>
      </view>

      <view class="filter-row">
        <text class="sub">区域</text>
        <view class="chips">
          <button
            v-for="r in ['', '安徽省内', '长三角']"
            :key="r"
            class="chip"
            :class="{ on: region === r }"
            @tap="region = r; load()"
          >
            {{ r || '全部' }}
          </button>
        </view>
      </view>

      <view class="filter-row">
        <text class="sub">梯度</text>
        <view class="chips">
          <button
            v-for="g in ['全部', '冲', '稳', '保']"
            :key="g"
            class="chip"
            :class="{ on: macro === g }"
            @tap="macro = g; load()"
          >
            {{ g }}
          </button>
        </view>
      </view>

      <view class="filter-row">
        <text class="sub">排序</text>
        <view class="chips">
          <button
            v-for="s in sortOptions"
            :key="s.value"
            class="chip"
            :class="{ on: sortBy === s.value }"
            @tap="sortBy = s.value; load()"
          >
            {{ s.label }}
          </button>
        </view>
      </view>
    </view>

    <view class="catalog">
    <view v-for="g in items.slice(0,visible)" :key="g.id" class="card">
      <view @tap="detail(g.id)">
        <view class="between">
          <view class="row">
            <text class="badge" :class="tone(g.gradient_tag)">{{ g.gradient_tag }}</text>
            <text
              v-if="g.admission_probability != null"
              class="prob-pill"
              :class="probTone(g.admission_probability)"
              @tap.stop="showProbDisclaimer"
            >
              录取概率 {{ g.admission_probability }}% <text class="info-icon">ⓘ</text>
            </text>
            <text v-if="!g.eligible" class="badge warn-badge">选科不符</text>
          </view>
          <text v-if="g.equivalent_score_gap != null" class="gap-pill">
            {{ gapText(g.equivalent_score_gap) }}
          </text>
          <text v-else class="sub">系数 {{ g.safety_factor.toFixed(2) }}</text>
        </view>
        <view class="school">
          {{ g.school_name }}
          <text class="sub">{{ g.group_code }}组 ›</text>
          <text v-if="g.campus" class="campus-tag">{{ g.campus }}</text>
          <text v-if="g.batch && g.batch !== '本科批'" class="batch-tag">{{ g.batch }}</text>
        </view>
        <view class="sub">
          {{ g.province }} · {{ g.city }}　{{ g.school_tags_json.join(' · ') }}　选科：{{ g.first_subject }}/{{ g.reselect_req }}
        </view>
        <view class="facts">
          <view class="fact">
            <view class="number">{{ g.min_score }}</view>
            <text class="sub">2025 最低分</text>
          </view>
          <view class="fact">
            <view class="number">{{ fmt(g.min_rank) }}</view>
            <text class="sub">最低位次</text>
          </view>
          <view class="fact">
            <view class="number">{{ fmt(g.matched_tuition) }}</view>
            <text class="sub">该专业学费</text>
          </view>
        </view>
        <view v-if="g.other_majors.length" class="bundle-box">
          <text class="sub">同组捆绑其他专业（调剂风险参考）：</text>
          <text>{{ g.other_majors.join('、') }}</text>
        </view>
        <view v-if="g.risk_tags_json.length" class="warning medium">
          {{ g.risk_tags_json.join(' · ') }}
        </view>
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
          :disabled="!g.eligible || selected(g.id)"
          @tap="add(g.id,[majorName])"
        >
          {{ !g.eligible ? '选科不符' : selected(g.id) ? '已加入' : '＋ 加入志愿表' }}
        </button>
      </view>
    </view>

    </view>
    <button v-if="visible < items.length" class="btn" @tap="visible+=24">加载更多专业组</button>
    <view v-if="!items.length" class="empty">当前筛选条件下暂无开设该专业的院校组</view>
    <view class="disclaimer-bar">{{ PROB_DISCLAIMER }}</view>
    <GroupFillModal />
  </view>
  </view>
</template>
<script setup>
import SiteHeader from '../../components/SiteHeader.vue'
import { ref } from 'vue'
import { onLoad } from '@dcloudio/uni-app'
import GroupFillModal from '../../components/GroupFillModal.vue'
import { request } from '../../utils/request'
import {
  state,
  activeProfile, loadSession,
  refreshPlans,
  refreshFavorites,
  isFavorited,
  toggleFavorite,
  selected,
  add,
  toggle,
  detail,
  tone,
  fmt,
  PROB_DISCLAIMER,
  showProbDisclaimer,
  probTone,
  gapText
} from '../../utils/store'

const majorName = ref('')
const category = ref('')
const total = ref(0)
const eligibleCount = ref(0)
const items = ref([])
const visible = ref(24)
let revision = 0
const onlyEligible = ref(false)
const region = ref('')
const macro = ref('全部')
const sortBy = ref('fit')

const sortOptions = [
  { label: '最贴合', value: 'fit' },
  { label: '位次优先', value: 'min_rank' },
  { label: '招生多', value: 'plan_count' }
]

async function load() {
  if (!majorName.value) return
  const token = ++revision
  const user = activeProfile()
  const res = await request('/majors/groups', 'POST', {
    major_name: majorName.value,
    first_subject: user?.first_subject || '物理',
    reselect_subjects: user?.reselect_subjects || ['化学', '生物'],
    rank: user?.rank || 26000,
    only_eligible: onlyEligible.value,
    region: region.value,
    macro_gradient: macro.value,
    sort_by: sortBy.value
  }, '')
  if (token !== revision) return
  visible.value = 24
  category.value = res.category
  total.value = res.total
  eligibleCount.value = res.eligible_count
  items.value = res.items || []
}

function toggleEligible() {
  onlyEligible.value = !onlyEligible.value
  load()
}

onLoad(async (q) => {
  majorName.value = decodeURIComponent(q.name || '')
  uni.setNavigationBarTitle({ title: majorName.value || '按专业选院校' })
  await loadSession()
  if (state.user) await Promise.all([refreshPlans(), refreshFavorites()])
  await load()
})
</script>
<style scoped>
.filter-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  margin-top: 8px;
}
.filter-row > .sub {
  flex-shrink: 0;
  padding-top: 4px;
}
.school {
  font-size: 18px;
  font-weight: 700;
  margin: 6px 0 3px;
}
.warn-badge {
  color: #b45309;
  background: #fef3c7;
}
.bundle-box {
  background: #f8fafc;
  border-radius: 8px;
  padding: 8px 10px;
  font-size: 12px;
  margin-top: 6px;
}
.small-primary {
  padding: 5px 10px;
  font-size: 12px;
}
</style>
