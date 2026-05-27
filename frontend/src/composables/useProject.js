import { ref } from 'vue'

export function useProject() {
  const projects = ref([])
  const currentProject = ref(null)
  const providers = ref([])
  const units = ref([])
  const documents = ref([])
  const tokenStats = ref([])
  const globalTokens = ref(0)
  const globalTokenStats = ref([])
  const loading = ref(true)

  async function loadProjects() {
    loading.value = true
    try {
      const response = await fetch('/api/projects')
      if (response.ok) {
        projects.value = await response.json()
      }
    } catch (error) {
      console.error('加载项目失败:', error)
    } finally {
      loading.value = false
    }
  }

  async function loadGlobalStats() {
    try {
      const response = await fetch('/api/tokens/global')
      if (response.ok) {
        const data = await response.json()
        globalTokens.value = data.total_tokens || 0
        globalTokenStats.value = data.by_provider || []
      }
    } catch (error) {
      console.error('加载统计失败:', error)
    }
  }

  async function loadProjectData(projectId) {
    try {
      const [provRes, unitRes, docRes, tokenRes] = await Promise.all([
        fetch(`/api/projects/${projectId}/providers`),
        fetch(`/api/projects/${projectId}/units`),
        fetch(`/api/projects/${projectId}/documents`),
        fetch(`/api/projects/${projectId}/tokens`)
      ])
      if (provRes.ok) providers.value = await provRes.json()
      if (unitRes.ok) units.value = await unitRes.json()
      if (docRes.ok) documents.value = await docRes.json()
      if (tokenRes.ok) tokenStats.value = await tokenRes.json()
    } catch (error) {
      console.error('加载项目数据失败:', error)
    }
  }

  async function loadUnitMessages(projectId, unitId) {
    try {
      const response = await fetch(`/api/projects/${projectId}/units/${unitId}/messages`)
      if (response.ok) {
        return await response.json()
      }
    } catch (error) {
      console.error('加载单元消息失败:', error)
    }
    return []
  }

  async function loadProjectMessages(projectId) {
    try {
      const response = await fetch(`/api/projects/${projectId}/messages`)
      if (response.ok) {
        return await response.json()
      }
    } catch (error) {
      console.error('加载项目消息失败:', error)
    }
    return []
  }

  async function loadProjectTokenStats(projectId) {
    try {
      const response = await fetch(`/api/projects/${projectId}/tokens`)
      if (response.ok) {
        const rawStats = await response.json()
        tokenStats.value = rawStats.map(stat => ({
          provider_name: stat.provider_name || '未知提供商',
          total_tokens: stat.total_tokens || 0,
          operations: stat.operation_count || stat.operations || 0,
          input_tokens: stat.prompt_tokens || 0,
          output_tokens: stat.completion_tokens || 0
        }))
        return tokenStats.value
      }
    } catch (error) {
      console.error('加载Token统计失败:', error)
    }
    return []
  }

  async function createProject(name, context) {
    const response = await fetch('/api/projects', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name, global_context: context })
    })
    if (!response.ok) throw new Error('创建项目失败')
    return await response.json()
  }

  async function addProvider(projectId, providerData) {
    const response = await fetch(`/api/projects/${projectId}/providers`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(providerData)
    })
    if (!response.ok) throw new Error('添加提供商失败')
    return await response.json()
  }

  async function startProject(projectId) {
    const response = await fetch(`/api/projects/${projectId}/start`, { method: 'POST' })
    if (!response.ok) {
      const error = await response.json()
      throw new Error(error.detail || '启动失败')
    }
    return await response.json()
  }

  async function resumeProject(projectId) {
    const response = await fetch(`/api/projects/${projectId}/resume`, { method: 'POST' })
    return await response.json()
  }

  async function pauseProject(projectId) {
    const response = await fetch(`/api/projects/${projectId}/pause`, { method: 'POST' })
    if (response.ok) {
      const data = await response.json()
      return data
    }
    return null
  }

  async function restartProject(projectId) {
    const response = await fetch(`/api/projects/${projectId}/restart`, { method: 'POST' })
    return response.ok
  }

  async function deleteProject(projectId) {
    await fetch(`/api/projects/${projectId}`, { method: 'DELETE' })
  }

  async function resolveUnit(projectId, unitId, conclusion, action) {
    await fetch(`/api/projects/${projectId}/units/${unitId}/resolve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ conclusion, action })
    })
  }

  async function testProvider(providerType, providerName, config) {
    const response = await fetch('/api/providers/test', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ provider_type: providerType, provider_name: providerName, config })
    })
    if (response.ok) return await response.json()
    return { success: false, message: '请求失败' }
  }

  return {
    projects,
    currentProject,
    providers,
    units,
    documents,
    tokenStats,
    globalTokens,
    globalTokenStats,
    loading,
    loadProjects,
    loadGlobalStats,
    loadProjectData,
    loadUnitMessages,
    loadProjectMessages,
    loadProjectTokenStats,
    createProject,
    addProvider,
    startProject,
    resumeProject,
    pauseProject,
    restartProject,
    deleteProject,
    resolveUnit,
    testProvider
  }
}
