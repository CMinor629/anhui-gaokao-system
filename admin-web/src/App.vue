<template>
  <div class="layout">
    <el-header class="header">
      <div class="brand">
        <strong>皖志愿 · PC 端全功能志愿工作台</strong>
        <el-tag size="small" :type="user?.role === 'advisor' ? 'success' : 'primary'" effect="plain">
          {{ user?.role === 'advisor' ? '志愿师协同模式' : '个人填报模式' }}
        </el-tag>
      </div>
      <div v-if="authed" class="header-right">
        <span class="user-info">
          当前考生：<strong>{{ activeStudent?.nickname || activeStudent?.username || user?.username }}</strong>
          （{{ activeStudent?.first_subject || user?.first_subject }} {{ activeStudent?.score || user?.score }}分 / {{ activeStudent?.rank || user?.rank }}位）
        </span>
        <el-button size="small" @click="policyDrawer = true">官方政策 RAG</el-button>
        <el-button size="small" @click="logout">退出登录</el-button>
      </div>
    </el-header>

    <el-main class="main">
      <!-- 登录卡片 -->
      <el-card v-if="!authed" class="login-card" shadow="hover">
        <template #header>
          <span>内部志愿师 / 考生账号登录</span>
        </template>
        <el-form :model="loginForm" label-width="64px" @submit.prevent="handleLogin">
          <el-form-item label="账号">
            <el-input v-model="loginForm.username" placeholder="演示志愿师：advisor" />
          </el-form-item>
          <el-form-item label="密码">
            <el-input v-model="loginForm.password" type="password" show-password placeholder="演示密码：advisor123" />
          </el-form-item>
          <el-form-item>
            <el-button type="primary" :loading="loading" @click="handleLogin">登录</el-button>
          </el-form-item>
        </el-form>
      </el-card>

      <!-- 登录后：左侧考生/方案常驻栏 + 右侧三大功能 Tab -->
      <el-row v-else :gutter="16">
        <el-col :span="5">
          <!-- 志愿师名下考生切换 -->
          <el-card v-if="user?.role === 'advisor'" shadow="never" style="margin-bottom: 12px">
            <template #header>
              <div class="between">
                <span>名下考生（{{ students.length }}）</span>
                <el-button link type="primary" @click="bindDialog = true">+ 绑定</el-button>
              </div>
            </template>
            <el-empty v-if="!students.length" description="暂未绑定考生" :image-size="40" />
            <div v-else class="plan-list">
              <div
                v-for="s in students"
                :key="s.student_id"
                class="plan-item"
                :class="{ active: activeStudentId === s.student_id }"
                @click="selectStudent(s.student_id)"
              >
                <div class="plan-name">{{ s.nickname || s.username }}</div>
                <div class="plan-meta">{{ s.first_subject }} {{ s.score }}分 · {{ s.rank }}位</div>
              </div>
            </div>
          </el-card>

          <!-- 志愿方案列表 -->
          <el-card shadow="never">
            <template #header>
              <div class="between">
                <span>志愿方案（{{ plans.length }}）</span>
                <el-button link type="primary" @click="newPlanDialog = true">+ 新建</el-button>
              </div>
            </template>
            <el-empty v-if="!plans.length" description="暂无方案" :image-size="40" />
            <div v-else class="plan-list">
              <div
                v-for="p in plans"
                :key="p.id"
                class="plan-item"
                :class="{ active: currentPlan?.id === p.id }"
                @click="selectPlan(p.id)"
              >
                <div class="plan-name">{{ p.plan_name }}</div>
                <div class="plan-meta">{{ p.batch_type }}{{ p.batch_sub_type ? '·' + p.batch_sub_type : '' }}</div>
              </div>
            </div>
          </el-card>
        </el-col>

        <el-col :span="19">
          <el-tabs v-model="activeTab" type="border-card" @tab-change="onTabChange">
            <!-- TAB 1: 志愿方案与批注 -->
            <el-tab-pane label="志愿表管理与批注" name="plan">
              <div v-if="currentPlan">
                <div class="between" style="margin-bottom: 12px">
                  <div>
                    <strong style="font-size: 16px">{{ currentPlan.plan_name }}</strong>
                    <el-tag size="small" style="margin-left: 8px">{{ currentPlan.batch_type }}</el-tag>
                    <el-tag v-if="currentPlan.batch_sub_type" size="small" type="info" style="margin-left: 6px">
                      {{ currentPlan.batch_sub_type }}
                    </el-tag>
                    <span class="sub-text" style="margin-left: 10px">
                      已填 {{ currentPlan.items.length }} / {{ currentPlan.batch_limit }} 组
                    </span>
                  </div>
                  <div style="display: flex; gap: 6px">
                    <el-button size="small" @click="handleAutoSort">防倒挂排序</el-button>
                    <el-button size="small" @click="runRiskCheck">风险体检</el-button>
                    <el-button size="small" type="success" plain @click="runSimulate">模拟投档</el-button>
                    <el-button size="small" type="primary" @click="handleExport">导出 Excel</el-button>
                  </div>
                </div>

                <el-alert
                  v-if="riskSummary"
                  :title="`健康分 ${riskSummary.health_score} · 风险提示 ${riskSummary.warnings.length} 条${riskSummary.warnings[0] ? '（' + riskSummary.warnings[0].message + '）' : ''}`"
                  :type="riskSummary.health_score >= 80 ? 'success' : 'warning'"
                  show-icon
                  style="margin-bottom: 10px"
                />

                <el-alert
                  v-if="simSummary"
                  :title="`模拟投档结果：${simSummary.outcome}${simSummary.projected_group ? ' → 第' + simSummary.projected_group.order_no + '志愿 ' + simSummary.projected_group.school_name + ' ' + simSummary.projected_group.group_code + '组' : ''}${simSummary.major_allocation?.allocated_major ? '（拟录 ' + simSummary.major_allocation.allocated_major + '）' : ''} · 录取概率 ${simSummary.outcome_probability?.['录取'] ?? 0}%`"
                  type="info"
                  show-icon
                  style="margin-bottom: 10px"
                />

                <div class="tag-bar">
                  <span class="tag-label">快捷经验标签（点击填入当前批注）：</span>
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

                <el-table :data="currentPlan.items" border stripe size="small">
                  <el-table-column prop="order_no" label="序" width="50" align="center" />
                  <el-table-column label="院校与专业组" min-width="210">
                    <template #default="{ row }">
                      <div><strong>{{ row.group.school_name }}</strong> {{ row.group.group_code }}组</div>
                      <div class="sub-text">{{ row.group.province }}·{{ row.group.city }} · {{ row.group.major_rule }} · 选科:{{ row.group.reselect_req }}</div>
                    </template>
                  </el-table-column>
                  <el-table-column label="2025最低分/位次" width="140">
                    <template #default="{ row }">
                      {{ row.group.min_score }}分 / {{ row.group.min_rank }}位
                    </template>
                  </el-table-column>
                  <el-table-column prop="gradient_tag" label="梯度" width="70" align="center">
                    <template #default="{ row }">
                      <el-tag
                        size="small"
                        :type="row.gradient_tag === '保' || row.gradient_tag === '超保' ? 'success' : row.gradient_tag === '稳' ? 'primary' : 'danger'"
                      >
                        {{ row.gradient_tag }}
                      </el-tag>
                    </template>
                  </el-table-column>
                  <el-table-column label="志愿师批注 / 经验标签" min-width="240">
                    <template #default="{ row }">
                      <el-input
                        v-model="commentDrafts[row.id]"
                        size="small"
                        placeholder="输入批注或点击上方标签"
                        @focus="activeItemId = row.id"
                      >
                        <template #append>
                          <el-button :loading="savingId === row.id" @click="saveComment(row)">保存</el-button>
                        </template>
                      </el-input>
                    </template>
                  </el-table-column>
                  <el-table-column label="操作" width="72" align="center">
                    <template #default="{ row }">
                      <el-button link type="danger" size="small" @click="removeItem(row)">移除</el-button>
                    </template>
                  </el-table-column>
                </el-table>
              </div>
              <el-empty v-else description="请先在左侧选择或新建一个志愿方案" />
            </el-tab-pane>

            <!-- TAB 2: 全量院校专业组检索与加表 -->
            <el-tab-pane label="全量院校检索与加表（2.5万+真实库）" name="recommend">
              <div class="filter-bar">
                <el-select v-model="recFilter.batch_type" style="width: 140px" size="small">
                  <el-option v-for="b in batchOptions" :key="b" :label="b" :value="b" />
                </el-select>
                <el-select v-model="recFilter.macro_gradient" style="width: 100px" size="small">
                  <el-option v-for="g in ['全部', '冲', '稳', '保', '难冲', '超保']" :key="g" :label="g" :value="g" />
                </el-select>
                <el-select v-model="recFilter.region" style="width: 115px" size="small" placeholder="地域">
                  <el-option label="全国" value="" />
                  <el-option label="安徽省内" value="安徽省内" />
                  <el-option label="长三角" value="长三角" />
                </el-select>
                <el-input v-model="recFilter.keyword" size="small" style="width: 190px" placeholder="搜院校或专业（如 计算机）" @keyup.enter="searchGroups(1)" />
                <el-input-number v-model="recFilter.max_tuition" size="small" :min="0" :step="2000" placeholder="最高学费" style="width: 130px" />
                <el-button type="primary" size="small" :loading="recLoading" @click="searchGroups(1)">检索</el-button>
              </div>

              <div class="sub-text" style="margin-bottom: 8px">
                共匹配 <strong>{{ recTotal }}</strong> 个真实专业组（按当前考生 {{ activeStudent?.first_subject || user?.first_subject }} {{ activeStudent?.rank || user?.rank }}位 智能测算）
              </div>

              <el-table :data="recItems" v-loading="recLoading" border stripe size="small">
                <el-table-column label="院校与专业组" min-width="210">
                  <template #default="{ row }">
                    <div>
                      <strong>{{ row.school_name }}</strong> {{ row.group_code }}组
                      <el-tag v-for="t in (row.school_tags_json || []).slice(0, 2)" :key="t" size="small" effect="plain" style="margin-left: 4px">{{ t }}</el-tag>
                    </div>
                    <div class="sub-text">{{ row.province }}·{{ row.city }} · 选科:{{ row.reselect_req }} · 学费:{{ row.tuition_min || '待查' }}</div>
                  </template>
                </el-table-column>
                <el-table-column label="2025分/位次" width="130">
                  <template #default="{ row }">
                    {{ row.min_score }}分 / {{ row.min_rank }}位
                  </template>
                </el-table-column>
                <el-table-column label="跨年走势" width="150">
                  <template #default="{ row }">
                    <span class="sub-text">{{ formatTrend(row.history_ranks_json) }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="梯度/概率" width="110" align="center">
                  <template #default="{ row }">
                    <el-tag size="small" :type="row.macro_gradient === '保' || row.macro_gradient === '超保' ? 'success' : row.macro_gradient === '稳' ? 'primary' : 'danger'">
                      {{ row.gradient_tag }}
                    </el-tag>
                    <div class="sub-text">{{ row.admission_probability }}%</div>
                  </template>
                </el-table-column>
                <el-table-column label="组内代表专业" min-width="200">
                  <template #default="{ row }">
                    <span class="sub-text">{{ (row.majors_json || []).slice(0, 4).map(m => m.name).join('、') || '见招生计划' }}</span>
                  </template>
                </el-table-column>
                <el-table-column label="加表" width="105" align="center">
                  <template #default="{ row }">
                    <el-button type="primary" size="small" plain @click="addGroupToPlan(row)">+ 加入志愿</el-button>
                  </template>
                </el-table-column>
              </el-table>

              <div style="margin-top: 12px; display: flex; justify-content: flex-end">
                <el-pagination
                  layout="prev, pager, next, total"
                  :total="recTotal"
                  :page-size="15"
                  :current-page="recPage"
                  @current-change="searchGroups"
                />
              </div>
            </el-tab-pane>

            <!-- TAB 3: AI 志愿规划助手 -->
            <el-tab-pane label="AI 志愿规划助手（规则引擎 + 政策 RAG）" name="ai">
              <div class="filter-bar">
                <el-select v-model="aiForm.batch_type" style="width: 150px" size="small">
                  <el-option v-for="b in batchOptions" :key="b" :label="b" :value="b" />
                </el-select>
                <el-input v-model="aiForm.prompt" size="small" style="flex: 1" placeholder="输入自然语言需求，如：长三角计算机/电子信息，保专业优先，学费不超1万，不要中外合作" @keyup.enter="runAiGenerate" />
                <el-button type="primary" size="small" :loading="aiLoading" @click="runAiGenerate">一键生成草案</el-button>
              </div>

              <div class="tag-bar">
                <span class="tag-label">快捷模板：</span>
                <el-tag
                  v-for="tpl in aiTemplates"
                  :key="tpl.label"
                  size="small"
                  class="exp-tag"
                  @click="useAiTemplate(tpl)"
                >
                  {{ tpl.label }}
                </el-tag>
              </div>

              <div v-if="aiResult">
                <el-alert :title="aiResult.reply" type="success" :closable="false" style="margin-bottom: 12px; white-space: pre-wrap" />

                <!-- 命中的官方政策 RAG 依据 -->
                <div v-if="aiResult.policy_references?.length" style="margin-bottom: 12px">
                  <div class="sub-text" style="font-weight: 600; margin-bottom: 6px">命中的官方政策依据（RAG）：</div>
                  <el-card v-for="pr in aiResult.policy_references" :key="pr.chunk_id" shadow="never" style="margin-bottom: 6px">
                    <div class="plan-name">{{ pr.title }}（{{ pr.category }}）</div>
                    <div class="sub-text">{{ pr.content }}</div>
                  </el-card>
                </div>

                <div class="between" style="margin-bottom: 8px">
                  <strong>草案明细：{{ aiResult.suggested_plan_name }}（共 {{ aiResult.draft_items.length }} 组，健康分 {{ aiResult.health_score }}）</strong>
                  <div style="display: flex; gap: 8px">
                    <el-button type="primary" size="small" :loading="aiApplying" @click="applyAiDraft(true)">保存为新志愿方案</el-button>
                    <el-button v-if="currentPlan" size="small" :loading="aiApplying" @click="applyAiDraft(false)">覆盖当前志愿表</el-button>
                  </div>
                </div>

                <el-table :data="aiResult.draft_items" border stripe size="small">
                  <el-table-column prop="order_no" label="序" width="50" align="center" />
                  <el-table-column label="院校与专业组" min-width="200">
                    <template #default="{ row }">
                      <strong>{{ row.school_name }}</strong> {{ row.group_code }}组
                      <div class="sub-text">{{ row.province }}·{{ row.city }} · {{ row.major_rule }}</div>
                    </template>
                  </el-table-column>
                  <el-table-column label="2025最低分/位次" width="135">
                    <template #default="{ row }">{{ row.min_score }}分 / {{ row.min_rank }}位</template>
                  </el-table-column>
                  <el-table-column prop="gradient_tag" label="梯度" width="70" align="center" />
                  <el-table-column label="推荐专业与理由" min-width="240">
                    <template #default="{ row }">
                      <div>{{ (row.selected_majors || []).join('、') }}</div>
                      <div class="sub-text">{{ row.reason }}</div>
                    </template>
                  </el-table-column>
                </el-table>
              </div>
              <el-empty v-else description="输入需求或点击上方快捷模板，生成可执行志愿表草案" />
            </el-tab-pane>
          </el-tabs>
        </el-col>
      </el-row>
    </el-main>

    <!-- 绑定考生弹窗 -->
    <el-dialog v-model="bindDialog" title="绑定名下考生" width="400px">
      <el-form :model="bindForm" label-width="80px">
        <el-form-item label="考生账号">
          <el-input v-model="bindForm.student_username" placeholder="输入考生手机号或用户名" />
        </el-form-item>
        <el-form-item label="备注">
          <el-input v-model="bindForm.note" placeholder="如：高三(2)班-意向长三角计算机" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="bindDialog = false">取消</el-button>
        <el-button type="primary" @click="handleBindStudent">确认绑定</el-button>
      </template>
    </el-dialog>

    <!-- 新建方案弹窗 -->
    <el-dialog v-model="newPlanDialog" title="新建志愿方案" width="400px">
      <el-form :model="newPlanForm" label-width="80px">
        <el-form-item label="方案名称">
          <el-input v-model="newPlanForm.plan_name" placeholder="如：2025普通本科批稳妥版" />
        </el-form-item>
        <el-form-item label="填报批次">
          <el-select v-model="newPlanForm.batch_type" style="width: 100%">
            <el-option v-for="b in batchOptions" :key="b" :label="b" :value="b" />
          </el-select>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="newPlanDialog = false">取消</el-button>
        <el-button type="primary" @click="handleCreatePlan">创建</el-button>
      </template>
    </el-dialog>

    <!-- 官方政策 RAG 检索抽屉 -->
    <el-drawer v-model="policyDrawer" title="安徽官方招生政策检索（RAG）" size="460px">
      <div style="display: flex; gap: 8px; margin-bottom: 12px">
        <el-input
          v-model="policyQuery"
          placeholder="如：公安体检视力要求、免费医学生违约、国家专项户籍"
          @keyup.enter="searchPolicy"
        />
        <el-button type="primary" @click="searchPolicy">检索</el-button>
      </div>
      <el-empty v-if="!policyItems.length" description="输入政策关键词检索官方原文片段" />
      <div v-else class="plan-list">
        <el-card v-for="item in policyItems" :key="item.chunk_id" shadow="never">
          <div class="plan-name">{{ item.title }}</div>
          <div class="plan-meta" style="margin-bottom: 6px">{{ item.category }} · 相关度 {{ item.score }}</div>
          <div style="font-size: 13px; line-height: 1.65; white-space: pre-wrap">{{ item.content }}</div>
        </el-card>
      </div>
    </el-drawer>
  </div>
</template>

<script setup>
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import { apiRequest, getToken, setToken, downloadPlanExcel } from './api'

const batchOptions = ['本科批', '本科提前批', '专项计划', '高职专科提前批', '高职专科批']
const experienceTags = ['大小年警惕', '专业清/级差慎报', '建议服从调剂', '中外合作高学费', '体检色盲色弱受限', '保底兜底稳妥']
const aiTemplates = [
  { label: '稳妥均衡 · 普通本科批', batch: '本科批', prompt: '按成绩生成一份稳妥均衡的普通本科批志愿表' },
  { label: '长三角 · 计算机/电子保专业', batch: '本科批', prompt: '长三角计算机和电子信息，保专业优先，学费不超过1万，不要中外合作' },
  { label: '本科提前批 · 公安类', batch: '本科提前批', prompt: '帮我规划本科提前批公安类志愿，并说明体检政审政策要求' },
  { label: '本科提前批 · 免费医学定向', batch: '本科提前批', prompt: '帮我规划本科提前批免费医学定向志愿，说明服务协议要求' },
  { label: '专项计划 · 国家/地方专项', batch: '专项计划', prompt: '帮我规划地方专项计划志愿' }
]

const authed = ref(Boolean(getToken()))
const loading = ref(false)
const user = ref(null)
const students = ref([])
const activeStudentId = ref(null)
const plans = ref([])
const currentPlan = ref(null)
const riskSummary = ref(null)
const simSummary = ref(null)
const commentDrafts = reactive({})
const activeItemId = ref(null)
const savingId = ref(null)
const activeTab = ref('plan')

const bindDialog = ref(false)
const bindForm = reactive({ student_username: '', note: '' })
const newPlanDialog = ref(false)
const newPlanForm = reactive({ plan_name: '', batch_type: '本科批' })
const policyDrawer = ref(false)
const policyQuery = ref('')
const policyItems = ref([])
const loginForm = reactive({ username: '', password: '' })

// 院校检索状态
const recLoading = ref(false)
const recItems = ref([])
const recTotal = ref(0)
const recPage = ref(1)
const recFilter = reactive({
  batch_type: '本科批',
  macro_gradient: '全部',
  region: '',
  keyword: '',
  max_tuition: null
})

// AI 助手状态
const aiLoading = ref(false)
const aiApplying = ref(false)
const aiResult = ref(null)
const aiForm = reactive({ batch_type: '本科批', prompt: '' })

const activeStudent = computed(() => {
  if (user.value?.role === 'advisor' && activeStudentId.value) {
    return students.value.find((s) => s.student_id === activeStudentId.value) || user.value
  }
  return user.value
})

async function handleLogin() {
  if (!loginForm.username || !loginForm.password) return ElMessage.warning('请填写账号和密码')
  loading.value = true
  try {
    const res = await apiRequest('/auth/login', {
      method: 'POST',
      body: { username: loginForm.username, password: loginForm.password }
    })
    setToken(res.access_token || res.token)
    user.value = res.user
    authed.value = true
    ElMessage.success('登录成功')
    await bootstrapWorkspace()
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
  students.value = []
  activeStudentId.value = null
  plans.value = []
  currentPlan.value = null
}

async function bootstrapWorkspace() {
  try {
    if (!user.value) user.value = await apiRequest('/auth/me')
    if (user.value.role === 'advisor') {
      students.value = await apiRequest('/advisor/students')
      if (students.value.length) await selectStudent(students.value[0].student_id)
    } else {
      await reloadCurrentPlans()
    }
  } catch (err) {
    ElMessage.error(err.message)
  }
}

async function selectStudent(studentId) {
  activeStudentId.value = studentId
  currentPlan.value = null
  riskSummary.value = null
  simSummary.value = null
  plans.value = await apiRequest(`/advisor/students/${studentId}/plans`)
  if (plans.value.length) await selectPlan(plans.value[0].id)
  if (activeTab.value === 'recommend') await searchGroups(1)
}

async function reloadCurrentPlans() {
  if (user.value?.role === 'advisor' && activeStudentId.value) {
    await selectStudent(activeStudentId.value)
  } else {
    plans.value = await apiRequest('/plans')
    if (plans.value.length && !currentPlan.value) await selectPlan(plans.value[0].id)
  }
}

async function handleBindStudent() {
  if (!bindForm.student_username.trim()) return ElMessage.warning('请输入考生账号')
  try {
    const bound = await apiRequest('/advisor/students', {
      method: 'POST',
      body: { student_username: bindForm.student_username.trim(), note: bindForm.note.trim() }
    })
    bindDialog.value = false
    bindForm.student_username = ''
    bindForm.note = ''
    ElMessage.success(`已绑定考生 ${bound.nickname || bound.username}`)
    students.value = await apiRequest('/advisor/students')
    await selectStudent(bound.student_id)
  } catch (err) {
    ElMessage.error(err.message)
  }
}

async function handleCreatePlan() {
  if (!newPlanForm.plan_name.trim()) return ElMessage.warning('请输入方案名称')
  try {
    const body = { plan_name: newPlanForm.plan_name.trim(), batch_type: newPlanForm.batch_type }
    if (user.value?.role === 'advisor' && activeStudentId.value) body.user_id = activeStudentId.value
    const created = await apiRequest('/plans', { method: 'POST', body })
    newPlanDialog.value = false
    newPlanForm.plan_name = ''
    await reloadCurrentPlans()
    await selectPlan(created.id)
    ElMessage.success('新建志愿方案成功')
  } catch (err) {
    ElMessage.error(err.message)
  }
}

async function selectPlan(planId) {
  riskSummary.value = null
  simSummary.value = null
  const detail = await apiRequest(`/plans/${planId}`)
  currentPlan.value = detail
  for (const item of detail.items || []) commentDrafts[item.id] = item.advisor_comment || ''
  activeItemId.value = detail.items?.[0]?.id || null
}

function appendTag(tag) {
  if (!activeItemId.value) return ElMessage.info('请先点击任意一行批注输入框')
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
    ElMessage.success(`已保存 #${row.order_no} ${row.group.school_name} 批注`)
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    savingId.value = null
  }
}

async function removeItem(row) {
  try {
    currentPlan.value = await apiRequest(`/plans/${currentPlan.value.id}/items/${row.id}`, { method: 'DELETE' })
    ElMessage.success(`已移除 ${row.group.school_name}`)
  } catch (err) {
    ElMessage.error(err.message)
  }
}

async function handleAutoSort() {
  if (!currentPlan.value) return
  try {
    currentPlan.value = await apiRequest(`/plans/${currentPlan.value.id}/auto-sort`, { method: 'POST' })
    ElMessage.success('已按位次防倒挂自动排序')
  } catch (err) {
    ElMessage.error(err.message)
  }
}

async function runRiskCheck() {
  if (!currentPlan.value) return
  try {
    riskSummary.value = await apiRequest(`/plans/${currentPlan.value.id}/risk-check`, { method: 'POST' })
  } catch (err) {
    ElMessage.error(err.message)
  }
}

async function runSimulate() {
  if (!currentPlan.value) return
  try {
    simSummary.value = await apiRequest(`/plans/${currentPlan.value.id}/simulate`, { method: 'POST' })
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

function onTabChange(name) {
  if (name === 'recommend' && !recItems.value.length) searchGroups(1)
}

async function searchGroups(page = 1) {
  const stu = activeStudent.value
  if (!stu) return
  recPage.value = page
  recLoading.value = true
  try {
    const res = await apiRequest('/recommend', {
      method: 'POST',
      body: {
        year: stu.year || 2025,
        first_subject: stu.first_subject || '物理',
        reselect_subjects: stu.reselect_subjects_json?.length ? stu.reselect_subjects_json : ['化学', '生物'],
        rank: stu.rank || 20000,
        batch_type: recFilter.batch_type,
        macro_gradient: recFilter.macro_gradient,
        region: recFilter.region,
        keyword: recFilter.keyword.trim(),
        max_tuition: recFilter.max_tuition || null,
        page,
        page_size: 15
      }
    })
    recItems.value = res.items || []
    recTotal.value = res.total || 0
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    recLoading.value = false
  }
}

function formatTrend(hist) {
  if (!hist?.length) return '-'
  return hist.slice(-2).map((h) => `${String(h.year).slice(2)}年:${h.min_rank}位`).join(' → ')
}

async function addGroupToPlan(group) {
  if (!currentPlan.value) return ElMessage.warning('请先在左侧选择或新建一个志愿方案')
  try {
    const updated = await apiRequest(`/plans/${currentPlan.value.id}/items`, {
      method: 'POST',
      body: { group_id: group.id }
    })
    currentPlan.value = updated
    for (const item of updated.items || []) commentDrafts[item.id] = item.advisor_comment || ''
    ElMessage.success(`已将 ${group.school_name} ${group.group_code}组 加入「${currentPlan.value.plan_name}」`)
  } catch (err) {
    ElMessage.error(err.message)
  }
}

function useAiTemplate(tpl) {
  aiForm.batch_type = tpl.batch
  aiForm.prompt = tpl.prompt
  runAiGenerate()
}

async function runAiGenerate() {
  if (!aiForm.prompt.trim()) return ElMessage.warning('请输入志愿规划需求')
  aiLoading.value = true
  try {
    aiResult.value = await apiRequest('/ai/assistant/generate', {
      method: 'POST',
      body: { prompt: aiForm.prompt.trim(), batch_type: aiForm.batch_type }
    })
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    aiLoading.value = false
  }
}

async function applyAiDraft(createNew) {
  if (!aiResult.value?.draft_items?.length) return
  aiApplying.value = true
  try {
    const items = aiResult.value.draft_items.map((d) => ({
      group_id: d.group_id,
      selected_majors: d.selected_majors || [],
      obey_adjustment: d.allow_obey_adjustment ? d.obey_adjustment : false,
      advisor_comment: d.reason || null
    }))
    const saved = await apiRequest('/ai/assistant/apply', {
      method: 'POST',
      body: {
        plan_id: createNew ? null : currentPlan.value?.id || null,
        create_new: createNew,
        plan_name: aiResult.value.suggested_plan_name,
        batch_type: aiResult.value.batch_type,
        batch_sub_type: aiResult.value.batch_sub_type || null,
        replace_existing: true,
        items
      }
    })
    await reloadCurrentPlans()
    await selectPlan(saved.id)
    activeTab.value = 'plan'
    ElMessage.success(createNew ? '已保存为新志愿方案' : '已覆盖更新当前志愿表')
  } catch (err) {
    ElMessage.error(err.message)
  } finally {
    aiApplying.value = false
  }
}

async function searchPolicy() {
  if (!policyQuery.value.trim()) return
  try {
    const res = await apiRequest(`/policies/search?q=${encodeURIComponent(policyQuery.value.trim())}&top_k=5`)
    policyItems.value = res.items || []
  } catch (err) {
    ElMessage.error(err.message)
  }
}

onMounted(() => {
  if (authed.value) bootstrapWorkspace()
})
</script>

<style scoped>
.layout { min-height: 100vh; background: #f5f7fa; }
.header { display: flex; align-items: center; justify-content: space-between; background: #fff; border-bottom: 1px solid #e2e8f0; }
.brand { display: flex; align-items: center; gap: 10px; font-size: 16px; }
.header-right { display: flex; align-items: center; gap: 10px; }
.user-info { font-size: 13px; color: #475569; }
.main { max-width: 1440px; margin: 0 auto; }
.login-card { max-width: 420px; margin: 64px auto; }
.between { display: flex; align-items: center; justify-content: space-between; }
.plan-list { display: flex; flex-direction: column; gap: 8px; }
.plan-item { padding: 9px 11px; border-radius: 8px; border: 1px solid #e2e8f0; cursor: pointer; }
.plan-item.active { border-color: #2563eb; background: #eff6ff; }
.plan-name { font-weight: 600; font-size: 13px; }
.plan-meta, .sub-text { font-size: 12px; color: #475569; margin-top: 2px; }
.tag-bar { display: flex; align-items: center; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
.tag-label { font-size: 12px; color: #475569; }
.exp-tag { cursor: pointer; }
.filter-bar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px; }
</style>
