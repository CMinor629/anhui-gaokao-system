<template>
  <div class="layout">
    <el-header class="header">
      <div class="brand">
        <strong>皖志愿 · 志愿师协同工作台</strong>
        <el-tag size="small" type="primary" effect="plain">MVP 骨架</el-tag>
      </div>
      <div v-if="authed" class="header-right">
        <span class="user-info">{{ user?.nickname || user?.phone }}（{{ user?.first_subject }} {{ user?.score }}分）</span>
        <el-button size="small" @click="logout">退出登录</el-button>
      </div>
    </el-header>

    <el-main class="main">
      <!-- 登录卡片 -->
      <el-card v-if="!authed" class="login-card" shadow="hover">
        <template #header>
          <span>志愿师 / 协同账号登录</span>
        </template>
        <el-form :model="loginForm" label-width="64px" @submit.prevent="handleLogin">
          <el-form-item label="手机号">
            <el-input v-model="loginForm.phone" placeholder="请输入 11 位手机号" />
          </el-form-item>
          <el-form-item label="密码">
            <el-input v-model="loginForm.password" type="password" show-password placeholder="请输入密码" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="loading" @click="handleLogin">登录</el-button>
          </el-form-item>
        </el-form>
      </el-card>

      <!-- 主工作区：左侧方案列表 + 右侧志愿表批注与经验标签 -->
      <el-row v-else :gutter="16">
        <el-col :span="6">
          <el-card shadow="never">
            <template #header>
              <div class="between">
                <span>志愿方案（{{ plans.length }}）</span>
                <el-button link type="primary" @click="loadPlans">刷新</el-button>
              </div>
            </template>
            <el-empty v-if="!plans.length" description="暂无志愿方案" />
            <div v-else class="plan-list">
              <div
                v-for="p in plans"
                :key="p.id"
                class="plan-item"
                :class="{ active: currentPlan?.id === p.id }"
                @click="selectPlan(p.id)"
              >
                <div class="plan-name">{{ p.plan_name }}</div>
                <div class="plan-meta">
                  {{ p.batch_type }}{{ p.batch_sub_type ? '·' + p.batch_sub_type : '' }} · {{ p.item_count }}组
                </div>
              </div>
            </div>
          </el-card>
        </el-col>

        <el-col :span="18">
          <el-card v-if="currentPlan" shadow="never">
            <template #header>
              <div class="between">
                <div>
                  <strong>{{ currentPlan.plan_name }}</strong>
                  <el-tag size="small" style="margin-left: 8px">{{ currentPlan.batch_type }}</el-tag>
                  <el-tag v-if="currentPlan.batch_sub_type" size="small" type="info" style="margin-left: 6px">
                    {{ currentPlan.batch_sub_type }}
                  </el-tag>
                </div>
                <div>
                  <el-button size="small" @click="runRiskCheck">风险体检</el-button>
                  <el-button size="small" type="primary" @click="handleExport">导出 Excel</el-button>
                </div>
              </div>
            </template>

            <!-- 风险摘要 -->
            <el-alert
              v-if="riskSummary"
              :title="`健康分 ${riskSummary.health_score} · 风险提示 ${riskSummary.warnings.length} 条`"
              :type="riskSummary.health_score >= 80 ? 'success' : 'warning'"
              show-icon
              style="margin-bottom: 12px"
            />

            <!-- 快捷经验标签工具条 -->
            <div class="tag-bar">
              <span class="tag-label">快捷经验标签（点击填入当前编辑批注）：</span>
              <el-tag
                v-for="tag in experienceTags"
                :key="tag"
                size="small"
                class="exp-tag"
                effect="plain"
                @click="appendTag(tag)"
              >
                + {{ tag }}
              </el-tag>
            </div>

            <!-- 志愿明细表 -->
            <el-table :data="currentPlan.items" border stripe size="small">
              <el-table-column prop="order_no" label="序" width="52" align="center" />
              <el-table-column label="院校与专业组" min-width="200">
                <template #default="{ row }">
                  <div><strong>{{ row.school_name }}</strong> {{ row.group_code }}组</div>
                  <div class="sub-text">{{ row.province }}·{{ row.city }} · {{ row.major_rule }}</div>
                </template>
              </el-table-column>
              <el-table-column label="2025最低分/位次" width="140">
                <template #default="{ row }">
                  {{ row.min_score }}分 / {{ row.min_rank }}位
                </template>
              </el-table-column>
              <el-table-column prop="gradient_tag" label="梯度" width="72" align="center">
                <template #default="{ row }">
                  <el-tag
                    size="small"
                    :type="row.gradient_tag === '保' || row.gradient_tag === '超保' ? 'success' : row.gradient_tag === '稳' ? 'primary' : 'danger'"
                  >
                    {{ row.gradient_tag }}
                  </el-tag>
                </template>
              </el-table-column>
              <el-table-column label="志愿师批注 / 经验标签" min-width="260">
                <template #default="{ row }">
                  <el-input
                    v-model="commentDrafts[row.id]"
                    size="small"
                    placeholder="输入批注或点击上方经验标签"
                    @focus="activeItemId = row.id"
                  >
                    <template #append>
                      <el-button :loading="savingId === row.id" @click="saveComment(row)">保存</el-button>
                    </template>
                  </el-input>
                </template>
              </el-table-column>
            </el-table>
          </el-card>
          <el-empty v-else description="请在左侧选择一个志愿方案" />
        </el-col>
      </el-row>
    </el-main>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { apiRequest, getToken, setToken, downloadPlanExcel } from './api'

const experienceTags = [
  '大小年警惕',
  '专业清/级差慎报',
  '建议服从调剂',
  '中外合作高学费',
  '体检色盲色弱受限',
  '保底兜底稳妥'
]

const authed = ref(Boolean(getToken()))
const loading = ref(false)
const user = ref(null)
const plans = ref([])
const currentPlan = ref(null)
const riskSummary = ref(null)
const commentDrafts = reactive({})
const activeItemId = ref(null)
const savingId = ref(null)

const loginForm = reactive({
  phone: '',
  password: ''
})

async function handleLogin() {
  if (!loginForm.phone || !loginForm.password) {
    ElMessage.warning('请填写手机号和密码')
    return
  }
  loading.value = true
  try {
    const res = await apiRequest('/auth/login', {
      method: 'POST',
      body: { phone: loginForm.phone, password: loginForm.password }
    })
    setToken(res.token)
    user.value = res.user
    authed.value = true
    ElMessage.success('登录成功')
    await loadPlans()
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    loading.value = false
  }
}

function logout() {
  setToken('')
  authed.value = false
  user.value = null
  plans.value = []
  currentPlan.value = null
}

async function loadPlans() {
  try {
    if (!user.value) {
      user.value = await apiRequest('/auth/me')
    }
    plans.value = await apiRequest('/plans')
    if (plans.value.length && !currentPlan.value) {
      await selectPlan(plans.value[0].id)
    }
  } catch (err) {
    ElMessage.error(err.message)
  }
}

async function selectPlan(planId) {
  riskSummary.value = null
  const detail = await apiRequest(`/plans/${planId}`)
  currentPlan.value = detail
  for (const item of detail.items || []) {
    commentDrafts[item.id] = item.advisor_comment || ''
  }
  activeItemId.value = detail.items?.[0]?.id || null
}

function appendTag(tag) {
  if (!activeItemId.value) {
    ElMessage.info('请先点击任意一行批注输入框')
    return
  }
  const cur = commentDrafts[activeItemId.value] || ''
  if (cur.includes(tag)) return
  commentDrafts[activeItemId.value] = cur ? `${cur}；[${tag}]` : `[${tag}]`
}

async function saveComment(row) {
  savingId.value = row.id
  try {
    const updated = await apiRequest(`/plans/${currentPlan.value.id}/items/${row.id}/comment`, {
      method: 'PATCH',
      body: { advisor_comment: commentDrafts[row.id] || '' }
    })
    currentPlan.value = updated
    ElMessage.success(`已保存 #${row.order_no} ${row.school_name} 批注`)
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    savingId.value = null
  }
}

async function runRiskCheck() {
  if (!currentPlan.value) return
  try {
    riskSummary.value = await apiRequest(`/plans/${currentPlan.value.id}/risk-check`, {
      method: 'POST'
    })
  } catch (err) {
    ElMessage.error(err.message)
  }
}

async function handleExport() {
  if (!currentPlan.value) return
  try {
    await downloadPlanExcel(currentPlan.value.id, currentPlan.value.plan_name)
  } catch (err) {
    ElMessage.error(err.message)
  }
}

onMounted(() => {
  if (authed.value) loadPlans()
})
</script>

<style scoped>
.layout {
  min-height: 100vh;
  background: #f5f7fa;
}
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #ffffff;
  border-bottom: 1px solid #e2e8f0;
}
.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 16px;
}
.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}
.user-info {
  font-size: 13px;
  color: #475569;
}
.main {
  max-width: 1360px;
  margin: 0 auto;
}
.login-card {
  max-width: 420px;
  margin: 64px auto;
}
.between {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.plan-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.plan-item {
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid #e2e8f0;
  cursor: pointer;
}
.plan-item.active {
  border-color: #2563eb;
  background: #eff6ff;
}
.plan-name {
  font-weight: 600;
  font-size: 14px;
}
.plan-meta,
.sub-text {
  font-size: 12px;
  color: #475569;
  margin-top: 2px;
}
.tag-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 12px;
}
.tag-label {
  font-size: 12px;
  color: #475569;
}
.exp-tag {
  cursor: pointer;
}
</style>
