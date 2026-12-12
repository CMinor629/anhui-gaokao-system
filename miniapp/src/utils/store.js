import { reactive } from 'vue'
import { batchName, clearDrafts } from './batches'
import { request, notice, getToken } from './request'

export const state = reactive({
  token: getToken(),
  trial: uni.getStorageSync('trial_profile') || null,
  planAction: '',
  planBatch: '',
  user: null,
  plans: [],
  plan: null,
  favorites: [],
  compare: uni.getStorageSync('compare_ids') || [],
  fillModal: {
    visible: false,
    group: null,
    selected: [],
    obey: true,
    comment: '',
    submitting: false
  }
})

const example = {
  first_subject: '物理',
  reselect_subjects: ['化学', '生物'],
  score: 600,
  rank: 27089,
  year: 2025
}

export function activeProfile() {
  return state.user || state.trial || example
}

export function setTrial(profile) {
  state.trial = profile
  uni.setStorageSync('trial_profile', profile)
}

export function preferences(user) {
  return {
    region: user.preferred_region || '',
    max_tuition: user.budget_max ?? null,
    exclude_risk_tags: [...(user.health_limits || [])]
  }
}

export function confirmReplace(plan) {
  if (!plan?.items.length) return Promise.resolve(true)
  return new Promise((resolve) =>
    uni.showModal({
      title: '覆盖当前方案？',
      content:
        '这将删除「' +
        plan.plan_name +
        '」中已填的 ' +
        plan.items.length +
        ' 个志愿，且无法撤销。',
      confirmText: '确认覆盖',
      success: (res) => resolve(res.confirm),
      fail: () => resolve(false)
    })
  )
}

export function planTool(action) {
  state.planAction = action
  goPlan()
}

let ticket = 0

export function setSession(auth) {
  state.token = auth.access_token
  state.user = auth.user
  uni.setStorageSync('auth_token', auth.access_token)
}

export function clearSession() {
  clearDrafts()
  state.planBatch = ''
  state.planAction = ''
  state.token = ''
  state.user = null
  state.plans = []
  state.plan = null
  state.favorites = []
  uni.removeStorageSync('auth_token')
  uni.removeStorageSync('active_plan')
}

export async function loadSession() {
  const token = getToken()
  state.token = token
  if (!token) {
    if (state.user) clearSession()
    return null
  }
  try {
    state.user = await request('/auth/me', 'GET', undefined, '', {
      silent: true,
      silent401: false
    })
    return state.user
  } catch {
    clearSession()
    return null
  }
}

export async function demoLogin() {
  const auth = await request('/auth/demo', 'POST', undefined, '正在进入体验')
  setSession(auth)
  await Promise.all([refreshPlans(), refreshFavorites()])
  return auth.user
}

export function requireLogin() {
  if (state.user) return true
  uni.showModal({
    title: '请先登录',
    content: '登录后可保存个人成绩档案、管理多套志愿方案和收藏备选院校。',
    confirmText: '去登录',
    success(res) {
      if (res.confirm) uni.navigateTo({ url: '/pages/auth/index' })
    }
  })
  return false
}

export async function selectPlan(id) {
  const token = ++ticket
  const plan = id ? await request('/plans/' + id, 'GET', undefined, '') : null
  if (token === ticket) {
    state.plan = plan
    uni.setStorageSync('active_plan', id || '')
  }
}

export async function refreshPlans(preferred) {
  if (!state.user) {
    state.plans = []
    state.plan = null
    return
  }
  state.plans = await request('/plans', 'GET', undefined, '')
  const id = preferred || uni.getStorageSync('active_plan')
  await selectPlan(
    state.plans.find((p) => p.id === id)?.id || state.plans[0]?.id
  )
}

export async function refreshFavorites() {
  if (!state.user) {
    state.favorites = []
    return
  }
  const list = await request('/favorites', 'GET', undefined, '')
  state.favorites = list.map((g) => g.id)
}

export function isFavorited(id) {
  return state.favorites.includes(id)
}

export async function toggleFavorite(id) {
  if (!requireLogin()) return
  const res = await request('/favorites/toggle', 'POST', { group_id: id }, '')
  state.favorites = res.group_ids
  notice(res.favorited ? '已加入备选收藏' : '已取消收藏')
}

export function selected(id) {
  return !!state.plan?.items.some((i) => i.group_id === id)
}

export function sameBatch(plan, group) {
  return (
    plan?.batch_type === group.batch &&
    (plan.batch_sub_type || '') === (group.batch_sub_type || '')
  )
}

// Ask before changing the active plan, and never overwrite an existing batch.
async function ensurePlan(group) {
  if (sameBatch(state.plan, group)) return true
  const matches = state.plans.filter((p) => sameBatch(p, group))
  const label = batchName(group.batch, group.batch_sub_type)
  const index = await new Promise((resolve) =>
    uni.showActionSheet({
      itemList: [
        ...matches.slice(0, 5).map((p) => '切换至 ' + p.plan_name),
        '新建 ' + label + ' 方案'
      ],
      success: (r) => resolve(r.tapIndex),
      fail: () => resolve(-1)
    })
  )
  if (index < 0) return false
  if (index < Math.min(matches.length, 5)) {
    await selectPlan(matches[index].id)
  } else {
    const plan = await request('/plans', 'POST', {
      plan_name:
        label + '方案' + (matches.length ? ' ' + (matches.length + 1) : ''),
      batch_type: group.batch,
      batch_sub_type: group.batch_sub_type || null
    })
    await refreshPlans(plan.id)
  }
  return sameBatch(state.plan, group)
}

export async function add(id, initialMajors = []) {
  if (!requireLogin()) return
  if (!state.plan) {
    await refreshPlans()
  }
  if (selected(id)) return
  const group = await request('/groups/' + id, 'GET', undefined, '加载专业列表')
  if (!(await ensurePlan(group))) return
  if (selected(id)) return notice('该专业组已在所选方案中')
  const valid = new Set((group.majors_json || []).map((m) => m.name))
  const prePicked = Array.isArray(initialMajors)
    ? initialMajors.filter((n) => valid.has(n)).slice(0, 6)
    : []
  state.fillModal.group = group
  state.fillModal.selected = prePicked
  state.fillModal.obey = group.allow_obey_adjustment !== false
  state.fillModal.comment = ''
  state.fillModal.submitting = false
  state.fillModal.visible = true
}

export function closeFillModal() {
  state.fillModal.visible = false
  state.fillModal.group = null
  state.fillModal.selected = []
  state.fillModal.comment = ''
  state.fillModal.submitting = false
}

export async function submitFillModal() {
  const modal = state.fillModal
  if (!modal.group || modal.submitting) return
  if (!modal.selected.length) {
    return notice('请至少勾选 1 个组内专业')
  }
  const pid = state.plan?.id
  if (!pid) return notice('请先在志愿表中新建方案')
  modal.submitting = true
  try {
    const result = await request('/plans/' + pid + '/items', 'POST', {
      group_id: modal.group.id,
      selected_majors: [...modal.selected],
      obey_adjustment:
        modal.group.allow_obey_adjustment === false ? false : modal.obey,
      advisor_comment: modal.comment.trim() || null
    })
    if (state.plan?.id === pid) state.plan = result
    closeFillModal()
    notice('已按所选专业顺序加入志愿表')
  } finally {
    modal.submitting = false
  }
}

export function toggle(id) {
  if (state.compare.includes(id))
    state.compare = state.compare.filter((i) => i !== id)
  else if (state.compare.length < 3) state.compare = [...state.compare, id]
  else return notice('最多可对比 3 个专业组')
  uni.setStorageSync('compare_ids', state.compare)
}

export function goHome() {
  uni.switchTab({ url: '/pages/index/index' })
}
export function goMajors() {
  uni.switchTab({ url: '/pages/majors/index' })
}
export function goAssistant() {
  uni.switchTab({ url: '/pages/assistant/index' })
}
export function goBatchPlan(batch) {
  state.planBatch = batch
  goPlan()
}
export function goPlan() {
  uni.switchTab({ url: '/pages/plan/index' })
}
export function goMine() {
  uni.switchTab({ url: '/pages/mine/index' })
}
export function goRecommend(params = '') {
  uni.navigateTo({
    url: '/pages/recommend/index' + (params ? '?' + params : '')
  })
}
export function goMajorSchools(name) {
  uni.navigateTo({
    url: '/pages/major-schools/index?name=' + encodeURIComponent(name)
  })
}
export function goSchools() {
  uni.navigateTo({ url: '/pages/schools/index' })
}
export function goScoreRank() {
  uni.navigateTo({ url: '/pages/score-rank/index' })
}
export function goCompare() {
  uni.navigateTo({ url: '/pages/compare/index' })
}
export function goFavorites() {
  if (!requireLogin()) return
  uni.navigateTo({ url: '/pages/favorites/index' })
}
export function goAuth() {
  uni.navigateTo({ url: '/pages/auth/index' })
}
export function detail(id) {
  uni.navigateTo({ url: '/pages/detail/index?id=' + id })
}

export const DATA_DISCLAIMER =
  '本系统数据为结构仿真测试数据，分数线、位次、招生计划与就业数据均非真实录取结果，严禁用于真实志愿填报决策。真实填报请以安徽省教育招生考试院官方发布为准。'

export const PROB_DISCLAIMER =
  '录取概率为基于历史数据的估算，仅供排序参考，不构成录取承诺。'

export function showProbDisclaimer() {
  uni.showModal({
    title: '录取概率说明',
    content: PROB_DISCLAIMER + '\n\n' + DATA_DISCLAIMER,
    showCancel: false,
    confirmText: '我知道了'
  })
}

export function probTone(prob) {
  const n = Number(prob || 0)
  if (n >= 70) return 'prob-high'
  if (n >= 40) return 'prob-mid'
  return 'prob-low'
}

export function gapText(gap) {
  if (gap === null || gap === undefined || Number.isNaN(Number(gap))) return ''
  const v = Number(gap)
  if (Math.abs(v) < 0.05) return '贴线 0分'
  return v > 0 ? `富余 +${v.toFixed(1)}分` : `差 ${Math.abs(v).toFixed(1)}分`
}

export function fmtTuition(minT, maxT) {
  const lo = Number(minT || 0)
  const hi = Number(maxT || 0)
  if (!lo && !hi) return '-'
  const f = (v) =>
    v >= 10000 ? (v / 10000).toFixed(1).replace(/\.0$/, '') + '万' : v + '元'
  return lo === hi ? f(lo) : `${f(lo)}–${f(hi)}`
}

export function tone(tag) {
  return tag?.includes('冲') ? 'rush' : tag?.includes('保') ? 'safe' : 'steady'
}

export function fmt(n) {
  return Number(n).toLocaleString('en-US')
}
