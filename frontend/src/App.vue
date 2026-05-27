<template>
  <div class="min-h-screen" style="background-color: #fdfbf1;">
    <AppHeader :currentView="currentView" :wsConnected="wsConnected" @go-home="goHome" />

    <main class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8" :class="currentView === 'project' ? 'h-[calc(100vh-4rem)] flex flex-col py-2 overflow-hidden' : 'py-8'">
      <!-- 首页 -->
      <HomeView
        v-if="currentView === 'home'"
        :projects="projects"
        :loading="loading"
        :globalTokens="globalTokens"
        :globalTokenStats="globalTokenStats"
        :availableProviders="availableProviders"
        @create-project="showCreateModal = true"
        @open-provider-config="openProviderConfig"
        @select-project="handleProjectClick"
        @delete-project="deleteProject"
      />

      <!-- 项目详情页 -->
      <ProjectView
        v-else-if="currentView === 'project'"
        :currentProject="currentProject"
        :currentPhase="currentPhase"
        :units="units"
        :documents="documents"
        :providers="providers"
        :tokenStats="tokenStats"
        :messages="messages"
        :unitMessages="unitMessages"
        :userMessages="userMessages"
        :allMessages="allMessages"
        :isAgentThinking="isAgentThinking"
        :thinkingRole="thinkingRole"
        :interventionRequired="interventionRequired"
        :wsConnected="wsConnected"
        :usePolling="usePolling"
        :aiCallFailed="aiCallFailed"
        :selectedUnit="selectedUnit"
        @start="startProject"
        @resume="resumeProject"
        @pause="pauseProject"
        @restart="restartProject"
        @restart-phase="restartCurrentPhase"
        @submit-feedback="submitFeedback"
        @skip-feedback="skipFeedback"
        @refresh-tokens="loadProjectTokenStats"
        @send-message="sendUserMessage"
        @interrupt="interruptAI"
        @resolve="resolveUnit"
        @select-unit="selectUnit"
        @optimize="handleOptimize"
        @complete="handleComplete"
        @retry-ai="retryFailedAI"
        @skip-ai="skipFailedAI"
        @optimize-doc="optimizeSingleDoc"
        @global-optimize="globalOptimize"
        @restart-unit="restartUnitDiscussion"
        @continue-unit="continueUnitDiscussion"
      />
    </main>

    <!-- 创建项目弹窗 -->
    <CreateProjectModal
      v-if="showCreateModal"
      :availableConfiguredProviders="availableConfiguredProviders"
      :availableProviders="availableProviders"
      :apiKeys="apiKeys"
      :showApiKeys="showApiKeys"
      @close="showCreateModal = false"
      @created="handleCreateProject"
    />

    <!-- AI配置弹窗 -->
    <ProviderConfigModal
      v-if="showProviderConfig"
      :availableProviders="availableProviders"
      :apiKeys="apiKeys"
      :showApiKeys="showApiKeys"
      :providerModels="providerModels"
      :customModels="customModels"
      :customProvider="customProvider"
      @close="showProviderConfig = false"
      @save-key="saveProviderKey"
      @test-provider="testProvider"
      @toggle-key="toggleKeyVisibility"
      @save-custom="saveCustomProvider"
      @test-custom="testCustomProvider"
      @save-all="saveAllProviderConfig"
      @update:apiKeys="apiKeys = $event"
      @update:providerModels="providerModels = $event"
      @update:customModels="customModels = $event"
    />
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { useWebSocket } from './composables/useWebSocket.js'
import { useProject } from './composables/useProject.js'
import AppHeader from './components/AppHeader.vue'
import HomeView from './views/HomeView.vue'
import ProjectView from './views/ProjectView.vue'
import CreateProjectModal from './components/CreateProjectModal.vue'
import ProviderConfigModal from './components/ProviderConfigModal.vue'

// ===== Composables =====
const {
  wsConnected, isAgentThinking, thinkingRole, currentPhase,
  messages, unitMessages, userMessages, interventionRequired, usePolling, aiCallFailed,
  setCallbacks, connectWebSocket, sendMessage, sendComplete, interruptAI: wsInterruptAI, disconnect, clearMessages
} = useWebSocket()

const {
  projects, currentProject: projCurrent, providers: projProviders, units: projUnits,
  documents: projDocs, tokenStats: projTokenStats, globalTokens, globalTokenStats, loading,
  loadProjects, loadGlobalStats, loadProjectData: projLoadProjectData,
  loadUnitMessages: projLoadUnitMessages, loadProjectMessages, loadProjectTokenStats: projLoadTokenStats,
  createProject: projCreateProject, addProvider, startProject: projStartProject,
  resumeProject: projResumeProject, pauseProject: projPauseProject,
  restartProject: projRestartProject, deleteProject: projDeleteProject, resolveUnit: projResolveUnit,
  testProvider: projTestProvider
} = useProject()

// Alias for template compatibility
const currentProject = projCurrent
const providers = projProviders
const units = projUnits
const documents = projDocs
const tokenStats = projTokenStats

// ===== Local State =====
const currentView = ref('home')
const selectedUnit = ref(null)
const activeTab = ref('units')
const showCreateModal = ref(false)
const showProviderConfig = ref(false)
const autoRefreshEnabled = ref(false)
const lastTokenRefresh = ref(null)
const availableConfiguredProviders = ref([])
let tokenRefreshInterval = null

const apiKeys = ref({ deepseek: '', kimi: '', qwen: '', glm: '', gemini: '', claude: '', gpt: '' })
const showApiKeys = ref({})
const providerModels = ref({})
const customModels = ref({})
const customProvider = ref({ name: '', baseUrl: '', apiKey: '', model: '', testing: false, testResult: null })

const availableProviders = ref([
  { name: 'DeepSeek', type: 'api', available: true, testing: false, testResult: null },
  { name: 'Kimi', type: 'api', available: true, testing: false, testResult: null },
  { name: 'Qwen', type: 'api', available: true, testing: false, testResult: null },
  { name: 'GLM', type: 'api', available: true, testing: false, testResult: null },
  { name: 'Gemini', type: 'api', available: true, testing: false, testResult: null },
  { name: 'Claude', type: 'api', available: true, testing: false, testResult: null },
  { name: 'GPT', type: 'api', available: true, testing: false, testResult: null },
  { name: 'Claude Code', type: 'cli', available: false, testing: false, testResult: null },
  { name: 'Codex', type: 'cli', available: false, testing: false, testResult: null }
])

// 合并用户消息和AI消息，按时间排序
const allMessages = computed(() => {
  const combined = [
    ...messages.value.map(msg => ({ ...msg, isUser: false })),
    ...userMessages.value.map(msg => ({ ...msg, isUser: true, role: 'User' }))
  ]
  return combined.sort((a, b) => {
    const timeA = new Date(a.created_at || 0).getTime()
    const timeB = new Date(b.created_at || 0).getTime()
    return timeA - timeB
  })
})

// ===== WebSocket Callbacks =====
const currentViewRef = { get value() { return currentView.value } }
const currentProjectRef = { get value() { return currentProject.value } }

setCallbacks({
  onStateChange(status, type, data) {
    if (type === 'phase') {
      const phaseMap = { expanding: 'expanding', discussing: 'discussing', generating: 'generating', reviewing: 'reviewing' }
      if (phaseMap[status] && currentProject.value) currentProject.value.status = phaseMap[status]
    } else if (type === 'state' && data) {
      // 更新单元状态
      if (data.unit_id && data.status) {
        const unit = units.value.find(u => u.id === data.unit_id)
        if (unit) unit.status = data.status
      }
      // 只在非单元级事件时更新项目状态（避免 unit "locked" 覆盖项目状态）
      if (!data.unit_id) {
        const newStatus = data.project_status || data.status || status
        if (newStatus && currentProject.value) currentProject.value.status = newStatus
      }
    } else if (type === 'poll_state') {
      if (currentProject.value) currentProject.value.status = status
    }
  },
  onUnitCreated(unit) {
    units.value.push(unit)
    // 自动选中策略：当前没选中 OR 当前选中的已 locked → 切到新单元
    const shouldAutoSelect = !selectedUnit.value ||
      selectedUnit.value.status === 'locked'
    if (shouldAutoSelect) {
      selectedUnit.value = unit
      loadUnitMessagesForSelected(unit.id)
    }
  },
  onDocumentGenerated(doc) {
    documents.value.push(doc)
  },
  onStageCompleted(stage) {
    const stageMap = { expand: 'expanded', discuss: 'discussed', generate: 'generated', review: 'reviewed', optimize: 'discussed' }
    if (stageMap[stage] && currentProject.value) currentProject.value.status = stageMap[stage]
  },
  onProjectCompleted() {
    if (currentProject.value) currentProject.value.status = 'completed'
  }
})

// ===== Routing =====
function handleHashChange() {
  const hash = window.location.hash

  if (hash.startsWith('#/project/')) {
    const projectId = hash.replace('#/project/', '')
    if (currentProject.value?.id === projectId && currentView.value === 'project') return
    if (projectId) loadAndOpenProject(projectId)
  } else {
    disconnect()
    currentView.value = 'home'
    currentProject.value = null
    activeTab.value = 'units'
    selectedUnit.value = null
    clearMessages()
    loadProjects()
    loadGlobalStats()
  }
}

async function loadAndOpenProject(projectId) {
  try {
    if (currentProject.value?.id === projectId && currentView.value === 'project') return

    const response = await fetch(`/api/projects/${projectId}`)
    if (response.ok) {
      const project = await response.json()
      currentProject.value = project
      currentView.value = 'project'
      activeTab.value = 'units'
      await nextTick()
      await loadProjectDataFull(project.id)
      connectWebSocket(project.id, scrollToBottom, currentViewRef, currentProjectRef)
    } else {
      window.location.hash = '#/'
    }
  } catch (error) {
    window.location.hash = '#/'
  }
}

// ===== Data Loading =====
async function loadProjectDataFull(projectId) {
  await projLoadProjectData(projectId)
  const dbMessages = await loadProjectMessages(projectId)
  if (dbMessages.length > 0) {
    // Preserve streaming messages that haven't been saved to DB yet
    const streamingMsgs = messages.value.filter(m => m.streaming)
    const existingIds = new Set(messages.value.map(m => m.id).filter(Boolean))
    const newMsgs = dbMessages.filter(m => !existingIds.has(m.id))
    if (newMsgs.length > 0 || streamingMsgs.length > 0) {
      // Merge: existing messages + new DB messages + preserved streaming messages
      const merged = [...messages.value, ...newMsgs]
      // Re-add streaming messages that might have been lost
      for (const sMsg of streamingMsgs) {
        if (!merged.some(m => m === sMsg)) {
          merged.push(sMsg)
        }
      }
      messages.value = merged.sort((a, b) => new Date(a.created_at) - new Date(b.created_at))
    }
  }
}

async function loadUnitMessagesForSelected(unitId) {
  if (!currentProject.value) return
  const rawMessages = await projLoadUnitMessages(currentProject.value.id, unitId)
  if (rawMessages.length > 0) {
    unitMessages.value = rawMessages.map(msg => ({
      id: msg.id || Date.now() + Math.random(),
      role: msg.role || msg.agent_role || '未知角色',
      content: msg.content || msg.message || '',
      provider_name: msg.provider_name || msg.provider || msg.agent_name || '',
      unit_id: msg.unit_id || unitId,
      created_at: msg.created_at || msg.timestamp || new Date().toISOString(),
      updated_at: msg.updated_at || msg.created_at || new Date().toISOString()
    }))
  } else {
    // 只显示属于该单元的流式消息，不做跨单元 fallback
    unitMessages.value = messages.value.filter(msg => msg.unit_id === unitId)
  }
}

// ===== Project Actions =====
function goHome() { window.location.hash = '#/' }

function handleProjectClick(project) {
  if (currentProject.value?.id === project.id && currentView.value === 'project' &&
      window.location.hash === `#/project/${project.id}`) return
  window.location.hash = `#/project/${project.id}`
}

function selectUnit(unit) {
  selectedUnit.value = unit
  // 立即清空旧单元消息，避免切换时看到上一个单元的内容
  unitMessages.value = []
  if (unit) loadUnitMessagesForSelected(unit.id)
}

async function startProject() {
  if (!currentProject.value) return
  try {
    await projStartProject(currentProject.value.id)
    currentProject.value.status = 'expanding'
  } catch (error) {
    alert(error.message || '启动失败')
  }
}

async function resumeProject() {
  if (!currentProject.value) return
  const statusBefore = currentProject.value.status  // 记录点击时的状态
  await projResumeProject(currentProject.value.id)

  // 只在 WebSocket 没有更新状态时才做乐观更新（避免覆盖已收到的正确状态）
  if (currentProject.value.status === statusBefore) {
    const statusTransitions = {
      'expanding': 'discussing',      // 需求扩展 → 群聊讨论
      'expand_feedback': 'discussing', // 需求扩展 → 群聊讨论
      'discussing': 'generating',      // 群聊讨论 → 文档生成
      'discussed': 'generating',
      'generated': 'optimizing',
      'paused': 'discussing'
    }
    const nextStatus = statusTransitions[statusBefore]
    if (nextStatus) {
      currentProject.value.status = nextStatus
    }
  }
}

async function submitFeedback(feedback) {
  if (!currentProject.value || !feedback) return
  try {
    const response = await fetch(`/api/projects/${currentProject.value.id}/requirement-feedback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ feedback })
    })
    if (response.ok) {
      currentProject.value.status = 'expanding'
    }
  } catch (error) {
    console.error('提交反馈失败:', error)
  }
}

async function skipFeedback() {
  if (!currentProject.value) return
  try {
    const response = await fetch(`/api/projects/${currentProject.value.id}/requirement-feedback`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ feedback: '' })
    })
    if (response.ok) {
      currentProject.value.status = 'expanding'
    }
  } catch (error) {
    console.error('跳过反馈失败:', error)
  }
}

async function handleOptimize(feedback) {
  if (!currentProject.value) return
  // 只发送用户反馈，不调 resume（workflow 的 _wait_for_signal 会直接消费这条消息）
  sendMessage(feedback || '请优化文档', 'user_guidance', selectedUnit.value?.id)
  currentProject.value.status = 'optimizing'
}

async function handleComplete() {
  if (!currentProject.value) return
  // 只发 complete 信号，不调 resume（避免双信号）
  sendComplete()
  currentProject.value.status = 'completed'
}

async function pauseProject() {
  if (!currentProject.value) return
  await projPauseProject(currentProject.value.id)
  currentProject.value.status = 'paused'
}

async function stopProject() {
  if (!currentProject.value) return
  if (!confirm('确定要停止当前讨论？')) return
  currentProject.value.status = 'paused'
  isAgentThinking.value = false
  thinkingRole.value = ''
  interventionRequired.value = false
  currentPhase.value = '已停止'
  disconnect()
}

async function restartProject() {
  if (!currentProject.value) return
  if (!confirm('确定要重新开始？这将清除所有讨论和文档。')) return
  const ok = await projRestartProject(currentProject.value.id)
  if (ok) {
    currentProject.value.status = 'init'
    clearMessages()
    units.value = []
    documents.value = []
    tokenStats.value = []
    activeTab.value = 'units'
  }
}

async function restartCurrentPhase() {
  if (!currentProject.value) return
  const phaseNames = {
    'expanding': '需求扩展',
    'expand_feedback': '需求扩展',
    'discussing': '群聊讨论',
    'discussed': '群聊讨论',
    'generating': '文档生成',
    'generated': '文档生成',
    'optimize': '优化迭代',
    'optimizing': '优化迭代'
  }
  const phaseName = phaseNames[currentProject.value.status] || '当前阶段'
  if (!confirm(`确定要重新开始${phaseName}阶段？`)) return

  try {
    const response = await fetch(`/api/projects/${currentProject.value.id}/restart-phase`, {
      method: 'POST'
    })
    if (response.ok) {
      const data = await response.json()
      // 清除消息并重新加载
      clearMessages()
      units.value = []
      documents.value = []
      // 更新项目状态
      if (data.new_status) {
        currentProject.value.status = data.new_status
      }
      // 重新加载项目数据
      await loadProjectDataFull(currentProject.value.id)
    } else {
      const error = await response.json()
      alert(error.detail || '重新开始阶段失败')
    }
  } catch (error) {
    console.error('重新开始阶段失败:', error)
    alert('重新开始阶段失败')
  }
}

async function deleteProject(projectId) {
  if (!confirm('确定删除该项目？')) return
  await projDeleteProject(projectId)
  await loadProjects()
  await loadGlobalStats()
}

async function resolveUnit(action) {
  if (!currentProject.value || !selectedUnit.value) return
  await projResolveUnit(currentProject.value.id, selectedUnit.value.id, `采用${action}方案`, action)
  interventionRequired.value = false
  selectedUnit.value.status = 'locked'
}

async function handleCreateProject(projectData) {
  try {
    const project = await projCreateProject(projectData.name, projectData.context)

    // 获取Leader的模型配置
    const leaderProvider = projectData.leader
    const leaderSelectedModel = providerModels.value[leaderProvider] || ''
    const leaderModel = leaderSelectedModel === 'custom' ? (customModels.value[leaderProvider] || '') : leaderSelectedModel

    const isCLI = leaderProvider === 'claude-code' || leaderProvider === 'codex'
    const leaderConfig = { api_key: apiKeys.value[leaderProvider] || '' }
    if (leaderModel) leaderConfig.model = leaderModel  // 只在有值时传 model

    await addProvider(project.id, {
      provider_type: isCLI ? 'cli' : 'api',
      provider_name: leaderProvider,
      role_name: 'Leader',
      config: leaderConfig
    })

    for (const discusser of projectData.discussers) {
      const isCLI2 = discusser.provider === 'claude-code' || discusser.provider === 'codex'

      // 获取讨论者的模型配置
      const discusserSelectedModel = providerModels.value[discusser.provider] || ''
      const discusserModel = discusserSelectedModel === 'custom' ? (customModels.value[discusser.provider] || '') : discusserSelectedModel

      let cfg
      if (discusser.provider === 'custom') {
        cfg = { api_key: discusser.custom?.apiKey || '', base_url: discusser.custom?.baseUrl || '', model: discusser.custom?.model || '' }
      } else {
        cfg = { api_key: apiKeys.value[discusser.provider] || '' }
        if (discusserModel) cfg.model = discusserModel  // 只在有值时传 model
      }
      await addProvider(project.id, {
        provider_type: isCLI2 ? 'cli' : 'api',
        provider_name: discusser.provider,
        role_name: '讨论者',
        config: cfg
      })
    }

    showCreateModal.value = false
    await nextTick()
    await loadProjects()
    await nextTick()
    window.location.hash = `#/project/${project.id}`
  } catch (error) {
    alert(error.message || '创建项目失败，请重试')
  }
}

function sendUserMessage(content) {
  const isInExpandPhase = ['expanding', 'expand_feedback'].includes(currentProject.value?.status)
  sendMessage(content, isInExpandPhase ? 'requirement' : 'user_guidance', selectedUnit.value?.id)
}

function interruptAI() {
  wsInterruptAI()
}

async function retryFailedAI() {
  if (!currentProject.value) return
  try {
    await fetch(`/api/projects/${currentProject.value.id}/retry-ai`, { method: 'POST' })
    aiCallFailed.value = null
  } catch (e) {
    console.error('触发重试失败:', e)
  }
}

async function skipFailedAI() {
  if (!currentProject.value) return
  try {
    await fetch(`/api/projects/${currentProject.value.id}/skip-ai`, { method: 'POST' })
    aiCallFailed.value = null
  } catch (e) {
    console.error('触发跳过失败:', e)
  }
}

async function optimizeSingleDoc({ docId, feedback }) {
  if (!currentProject.value) return
  try {
    await fetch(`/api/projects/${currentProject.value.id}/optimize-doc`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ doc_id: docId, feedback })
    })
  } catch (e) {
    console.error('局部优化失败:', e)
  }
}

async function globalOptimize() {
  if (!currentProject.value) return
  try {
    await fetch(`/api/projects/${currentProject.value.id}/global-optimize`, { method: 'POST' })
  } catch (e) {
    console.error('全局优化失败:', e)
  }
}

async function restartUnitDiscussion(unit) {
  if (!currentProject.value || !unit) return
  if (!confirm(`确定要重新开始「${unit.title}」的讨论？将清除该单元所有讨论记录。`)) return
  try {
    await fetch(`/api/projects/${currentProject.value.id}/units/${unit.id}/restart-discussion`, { method: 'POST' })
    unit.status = 'discussing'
    selectUnit(unit)
  } catch (e) {
    console.error('重新开始讨论失败:', e)
  }
}

async function continueUnitDiscussion(unit) {
  if (!currentProject.value || !unit) return
  try {
    await fetch(`/api/projects/${currentProject.value.id}/units/${unit.id}/continue-discussion`, { method: 'POST' })
    unit.status = 'discussing'
    selectUnit(unit)
  } catch (e) {
    console.error('继续讨论失败:', e)
  }
}

// ===== Token Stats =====
async function loadProjectTokenStats() {
  if (!currentProject.value) return
  await projLoadTokenStats(currentProject.value.id)
  lastTokenRefresh.value = new Date().toISOString()
}

// ===== Provider Config =====
async function loadConfiguredProviders() {
  const savedKeys = localStorage.getItem('xiezhi_api_keys')
  if (savedKeys) {
    const keys = JSON.parse(savedKeys)
    availableConfiguredProviders.value = Object.entries(keys)
      .filter(([, v]) => v && v.trim())
      .map(([k]) => ({ id: k, name: k.charAt(0).toUpperCase() + k.slice(1), provider_name: k, configured: true, tested: false }))
  }
}

function openProviderConfig() {
  showProviderConfig.value = true
  checkCLIStatus()
}

async function checkCLIStatus() {
  try {
    const response = await fetch('/api/cli-status')
    if (response.ok) {
      const status = await response.json()
      availableProviders.value.forEach(p => {
        if (p.type === 'cli') {
          const key = p.name.toLowerCase().replace(' ', '-')
          if (status[key]) p.available = status[key].available
        }
      })
    }
  } catch (error) {
    console.error('检测CLI状态失败:', error)
  }
}

async function testProvider(provider) {
  provider.testing = true
  provider.testResult = null
  try {
    const providerName = provider.name.toLowerCase().replace(' ', '-')
    // 获取选中的模型（包括自定义模型）
    const selectedModel = providerModels.value[providerName] || ''
    const model = selectedModel === 'custom' ? (customModels.value[providerName] || '') : selectedModel
    provider.testResult = await projTestProvider(provider.type, providerName, {
      api_key: apiKeys.value[providerName] || '',
      model: model
    })
  } catch (error) {
    provider.testResult = { success: false, message: `连接错误: ${error.message}` }
  } finally {
    provider.testing = false
  }
}

async function testCustomProvider(customProv) {
  customProv.testing = true
  customProv.testResult = null
  try {
    customProv.testResult = await projTestProvider('api', 'custom', {
      api_key: customProv.apiKey,
      base_url: customProv.baseUrl,
      model: customProv.model || 'gpt-3.5-turbo'
    })
  } catch (error) {
    customProv.testResult = { success: false, message: `连接错误: ${error.message}` }
  } finally {
    customProv.testing = false
  }
}

function saveProviderKey(providerName) {
  // 行内「保存」要把整行配置都持久化：API Key + 模型 + 自定义模型
  localStorage.setItem('xiezhi_api_keys', JSON.stringify({ ...apiKeys.value }))
  localStorage.setItem('xiezhi_provider_models', JSON.stringify({ ...providerModels.value }))
  localStorage.setItem('xiezhi_custom_models', JSON.stringify({ ...customModels.value }))
  const provider = availableProviders.value.find(p => p.name.toLowerCase() === providerName)
  if (provider) {
    provider.testResult = { success: true, message: '✅ 已保存' }
    setTimeout(() => { if (provider.testResult?.message === '✅ 已保存') provider.testResult = null }, 3000)
  }
}

function saveCustomProvider(customProv) {
  if (!customProv.name || !customProv.baseUrl || !customProv.apiKey) {
    customProv.testResult = { success: false, message: '❌ 请填写完整信息' }
    return
  }
  const saved = JSON.parse(localStorage.getItem('xiezhi_custom_providers') || '[]')
  const idx = saved.findIndex(p => p.name === customProv.name)
  if (idx >= 0) saved[idx] = { ...customProv }
  else saved.push({ ...customProv })
  localStorage.setItem('xiezhi_custom_providers', JSON.stringify(saved))
  customProv.testResult = { success: true, message: '✅ 自定义提供商已保存' }
  setTimeout(() => { if (customProv.testResult?.message === '✅ 自定义提供商已保存') customProv.testResult = null }, 3000)
}

function saveAllProviderConfig() {
  localStorage.setItem('xiezhi_api_keys', JSON.stringify(apiKeys.value))
  localStorage.setItem('xiezhi_provider_models', JSON.stringify(providerModels.value))
  localStorage.setItem('xiezhi_custom_models', JSON.stringify(customModels.value))
  loadConfiguredProviders()
  const msg = '✅ 所有配置已保存'
  availableProviders.value.forEach(p => {
    if (p.type === 'api' && apiKeys.value[p.name.toLowerCase()]) p.testResult = { success: true, message: msg }
  })
  setTimeout(() => { availableProviders.value.forEach(p => { if (p.testResult?.message === msg) p.testResult = null }) }, 3000)
}

function toggleKeyVisibility(key) {
  showApiKeys.value[key] = !showApiKeys.value[key]
}

// ===== Lifecycle =====
onMounted(() => {
  loadProjects()
  loadGlobalStats()
  loadConfiguredProviders()

  const savedKeys = localStorage.getItem('xiezhi_api_keys')
  if (savedKeys) {
    try { apiKeys.value = JSON.parse(savedKeys) } catch (e) { console.error('解析保存的API Keys失败:', e) }
  }

  const savedModels = localStorage.getItem('xiezhi_provider_models')
  if (savedModels) {
    try { providerModels.value = JSON.parse(savedModels) } catch (e) { console.error('解析保存的模型配置失败:', e) }
  }

  const savedCustomModels = localStorage.getItem('xiezhi_custom_models')
  if (savedCustomModels) {
    try { customModels.value = JSON.parse(savedCustomModels) } catch (e) { console.error('解析保存的自定义模型失败:', e) }
  }

  window.addEventListener('hashchange', handleHashChange)
  handleHashChange()

  // 模型/自定义模型变化时自动持久化，避免用户切换模型后忘记保存导致下次打开回到默认值
  watch(providerModels, (val) => {
    localStorage.setItem('xiezhi_provider_models', JSON.stringify(val))
  }, { deep: true })

  watch(customModels, (val) => {
    localStorage.setItem('xiezhi_custom_models', JSON.stringify(val))
  }, { deep: true })
})

onUnmounted(() => {
  disconnect()
  if (tokenRefreshInterval) clearInterval(tokenRefreshInterval)
  window.removeEventListener('hashchange', handleHashChange)
})

// Helper for scrollToBottom (used by WebSocket callback)
function scrollToBottom() {
  nextTick(() => {
    const container = document.querySelector('.discussion-scroll')
    if (container) container.scrollTop = container.scrollHeight
  })
}
</script>
