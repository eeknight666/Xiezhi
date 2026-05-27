import { nextTick } from 'vue'
import { marked } from 'marked'
import DOMPurify from 'dompurify'

export function useHelpers() {
  // ===== Number/Time Formatting =====
  function formatNumber(num) {
    if (!num) return '0'
    if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M'
    if (num >= 1000) return (num / 1000).toFixed(1) + 'K'
    return num.toString()
  }

  function formatTime(dateStr) {
    if (!dateStr) return ''
    return new Date(dateStr).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
  }

  function formatDate(dateStr) {
    if (!dateStr) return ''
    return new Date(dateStr).toLocaleDateString('zh-CN')
  }

  function renderMarkdown(content) {
    return DOMPurify.sanitize(marked(content || ''))
  }

  function scrollToBottom() {
    nextTick(() => {
      const container = document.querySelector('.discussion-scroll')
      if (container) {
        // 只在用户已经在底部附近（100px 内）时才自动滚动，避免打断用户阅读
        const isNearBottom = container.scrollHeight - container.scrollTop - container.clientHeight < 100
        if (isNearBottom) {
          container.scrollTop = container.scrollHeight
        }
      }
    })
  }

  // ===== Status Helpers =====
  function getStatusClass(s) {
    const c = {
      init: 'badge-teal', expand_feedback: 'badge-blue', expanded: 'badge-teal',
      discussing: 'badge-teal animate-breathe', discussed: 'badge-orange',
      generating: 'badge-teal', generated: 'badge-orange',
      reviewing: 'badge-teal', completed: 'badge-green',
      error: 'badge-red', paused: 'badge-orange',
      optimize: 'badge-blue', optimizing: 'badge-teal animate-breathe'
    }
    return c[s] || 'badge-teal'
  }

  function getStatusText(s) {
    const t = {
      init: '待开始', expanding: '需求扩展中', expand_feedback: '等待反馈',
      expanded: '需求扩展完成', discussing: '讨论中', discussed: '讨论完成',
      generating: '生成中', generated: '生成完成', reviewing: '审核中',
      reviewed: '审核完成', completed: '已完成', error: '错误',
      paused: '已暂停', pending: '等待中', locked: '已锁定',
      optimize: '优化中', optimizing: '正在优化文档'
    }
    return t[s] || s
  }

  function getStatusIcon(s) {
    return s === 'locked' ? '✅' : s === 'discussing' ? '💬' : '⏳'
  }

  function getCurrentProgressText(currentProject) {
    if (!currentProject) return '未知状态'
    const t = {
      init: '项目初始化完成，等待开始',
      expanding: 'Leader正在分析需求...',
      expand_feedback: '请回答Leader的问题，明确需求',
      expanded: '需求扩展完成，等待进入讨论',
      discussing: 'AI团队正在群聊讨论中',
      discussed: '讨论完成，可以生成文档或完成项目',
      generating: '正在生成文档...',
      generated: '文档生成完成，可以优化或完成',
      reviewing: '正在审核文档...',
      reviewed: '文档审核完成',
      optimize: '请提供优化建议或完成项目',
      optimizing: '正在优化文档...',
      completed: '项目全部完成',
      error: '发生错误',
      paused: '项目已暂停'
    }
    return t[currentProject.status] || `状态：${currentProject.status}`
  }

  function getPhaseText(currentProject, currentPhase) {
    const p = {
      init: '等待开始', expanding: '需求扩展中', expand_feedback: '请回答Leader的问题',
      expanded: '需求已扩展，等待确认', discussing: 'AI讨论中，你可以参与',
      discussed: '讨论完成，可以优化文档或完成',
      generating: '生成文档中', generated: '文档已生成，等待确认',
      reviewing: '审核文档中', optimize: '请提供优化建议',
      optimizing: '正在优化文档', completed: '已完成', error: '发生错误', paused: '已暂停'
    }
    return currentPhase || p[currentProject?.status] || '等待开始'
  }

  // ===== Role/Avatar Helpers =====
  function getAvatarClass(r) {
    if (r === 'Leader' || r?.includes('Leader')) return 'bg-orange-600'
    if (r?.includes('架构')) return 'bg-orange-600'
    if (r?.includes('执行')) return 'bg-red-600'
    if (r === 'User') return 'bg-green-600'
    if (r?.includes('测试')) return 'bg-yellow-600'
    if (r?.includes('运维')) return 'bg-teal-600'
    return 'bg-teal-900/50'
  }

  function getRoleIcon(r) {
    if (r === 'Leader' || r?.includes('Leader')) return '👑'
    if (r?.includes('讨论者')) return '💬'
    if (r?.includes('架构')) return '🏗️'
    if (r?.includes('执行')) return '⚡'
    if (r === 'User') return '👤'
    if (r?.includes('测试')) return '🧪'
    if (r?.includes('运维')) return '🔧'
    return '🤖'
  }

  function getRoleNameClass(r) {
    if (r === 'Leader' || r?.includes('Leader')) return 'text-teal-700'
    if (r?.includes('架构')) return 'text-orange-600'
    if (r?.includes('执行')) return 'text-red-600'
    if (r === 'User') return 'text-green-700'
    if (r?.includes('测试')) return 'text-yellow-600'
    if (r?.includes('运维')) return 'text-teal-700'
    return 'text-orange-600'
  }

  function getBubbleClass(r) {
    if (r === 'User') return 'bg-green-50 border border-green-200'
    if (r === 'Leader' || r?.includes('Leader')) return 'bg-teal-50 border border-teal-200'
    if (r?.includes('架构')) return 'bg-orange-50 border border-orange-200'
    if (r?.includes('执行')) return 'bg-red-50 border border-red-200'
    if (r?.includes('测试')) return 'bg-yellow-50 border border-yellow-200'
    if (r?.includes('运维')) return 'bg-blue-50 border border-blue-200'
    return 'bg-slate-50 border border-slate-200'
  }

  // ===== Step/Progress Helpers =====
  function getStepBackgroundClass(stepId, s) {
    return isStepCompleted(stepId, s) ? 'bg-green-50 border border-green-200'
      : isStepCurrent(stepId, s) ? 'bg-teal-50 border border-teal-200'
      : 'bg-slate-50 border border-slate-200'
  }

  function getStepDescriptionClass(stepId, s) {
    return isStepCompleted(stepId, s) ? 'text-green-600'
      : isStepCurrent(stepId, s) ? 'text-teal-600'
      : 'text-slate-500'
  }

  function getStepClass(stepId, s) {
    return isStepCompleted(stepId, s) ? 'bg-green-500 text-white'
      : isStepCurrent(stepId, s) ? 'bg-teal-600 text-white animate-pulse'
      : 'bg-slate-200 text-slate-400'
  }

  function getStepTextClass(stepId, s) {
    return isStepCompleted(stepId, s) ? 'text-green-700'
      : isStepCurrent(stepId, s) ? 'text-teal-700 font-semibold'
      : 'text-slate-500'
  }

  function isStepCompleted(stepId, s) {
    const m = {
      init: [],
      expanding: ['init'], expand_feedback: ['init'],
      expanded: ['init', 'expanding'],
      discussing: ['init', 'expanding'],
      discussed: ['init', 'expanding', 'discussing'],
      generating: ['init', 'expanding', 'discussing'],
      generated: ['init', 'expanding', 'discussing', 'generating'],
      optimize: ['init', 'expanding', 'discussing', 'generating'],
      optimizing: ['init', 'expanding', 'discussing', 'generating'],
      completed: ['init', 'expanding', 'discussing', 'generating', 'optimize', 'completed']
    }
    return (m[s] || []).includes(stepId)
  }

  function isStepCurrent(stepId, s) {
    if (s === 'paused' || s === 'error') return false
    const m = {
      init: 'init', expanding: 'expanding', expand_feedback: 'expanding',
      expanded: null,           // 需求扩展完成，等待进入讨论（过渡态）
      discussing: 'discussing', discussed: null,  // 讨论完成，等待用户决定（过渡态）
      generating: 'generating', generated: null,  // 文档生成完成，等待用户决定（过渡态）
      optimize: 'optimize', optimizing: 'optimize',
      completed: null
    }
    return m[s] === stepId
  }

  // ===== Model Options =====
  function getModelOptions(providerName) {
    const opts = {
      'DeepSeek': [
        { value: 'deepseek-chat', label: 'DeepSeek Chat' },
        { value: 'deepseek-coder', label: 'DeepSeek Coder' },
        { value: 'deepseek-v4-pro', label: 'deepseek-v4-pro' }
      ],
      'Kimi': [
        { value: 'kimi-k2.5', label: 'Kimi K2.5' },
        { value: 'kimi-k2.6', label: 'Kimi K2.6' },
        { value: 'moonshot-v1-8k', label: 'Moonshot 8K (旧)' },
        { value: 'moonshot-v1-32k', label: 'Moonshot 32K (旧)' },
        { value: 'moonshot-v1-128k', label: 'Moonshot 128K (旧)' }
      ],
      'Qwen': [
        { value: 'qwen3.5-plus', label: 'Qwen3.5 Plus (推荐)' },
        { value: 'qwen3-max', label: 'Qwen3 Max (深度思考)' },
        { value: 'qwen3-plus', label: 'Qwen3 Plus (深度思考)' },
        { value: 'qwen-max', label: 'Qwen Max' },
        { value: 'qwen-plus', label: 'Qwen Plus' },
        { value: 'qwen-turbo', label: 'Qwen Turbo' }
      ],
      'GLM': [
        { value: 'glm-4', label: 'GLM-4' },
        { value: 'glm-4-air', label: 'GLM-4 Air' },
        { value: 'glm-4-flash', label: 'GLM-4 Flash' }
      ],
      'Gemini': [
        { value: 'gemini-pro', label: 'Gemini Pro' },
        { value: 'gemini-pro-vision', label: 'Gemini Pro Vision' },
        { value: 'gemini-1.5-pro', label: 'Gemini 1.5 Pro' }
      ],
      'Claude': [
        { value: 'claude-3-haiku', label: 'Claude 3 Haiku' },
        { value: 'claude-3-sonnet', label: 'Claude 3 Sonnet' },
        { value: 'claude-3-opus', label: 'Claude 3 Opus' },
        { value: 'claude-3-5-sonnet', label: 'Claude 3.5 Sonnet' }
      ],
      'GPT': [
        { value: 'gpt-3.5-turbo', label: 'GPT-3.5 Turbo' },
        { value: 'gpt-4', label: 'GPT-4' },
        { value: 'gpt-4-turbo', label: 'GPT-4 Turbo' },
        { value: 'gpt-4o', label: 'GPT-4o' }
      ]
    }
    return opts[providerName] || []
  }

  // ===== Provider Status Helpers =====
  function getProviderStatusClass(provider, apiKeys) {
    if (provider.testResult) return provider.testResult.success ? 'badge-green' : 'badge-red'
    if (provider.type === 'cli') return provider.available ? 'badge-green' : 'badge-red'
    return apiKeys[provider.name.toLowerCase()]?.trim() ? 'badge-orange' : 'badge-red'
  }

  function getProviderStatusText(provider, apiKeys) {
    if (provider.testResult) return provider.testResult.success ? '已测试' : '测试失败'
    if (provider.type === 'cli') return provider.available ? '可用' : '不可用'
    return apiKeys[provider.name.toLowerCase()]?.trim() ? '已配置' : '未配置'
  }

  // ===== Discussion Helpers =====
  function getDiscussionTitle(selectedUnit, currentProject) {
    if (selectedUnit) return selectedUnit.title
    const map = { expanding: '需求扩展讨论', discussing: '群聊讨论', generating: '文档生成', reviewing: '文档审核' }
    return map[currentProject?.status] || '讨论区'
  }

  // ===== Download Helper =====
  function downloadDoc(doc) {
    const blob = new Blob([doc.content], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${doc.title}.md`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    URL.revokeObjectURL(url)
  }

  return {
    formatNumber, formatTime, formatDate, renderMarkdown, scrollToBottom,
    getStatusClass, getStatusText, getStatusIcon, getCurrentProgressText, getPhaseText,
    getAvatarClass, getRoleIcon, getRoleNameClass, getBubbleClass,
    getStepBackgroundClass, getStepDescriptionClass, getStepClass, getStepTextClass,
    isStepCompleted, isStepCurrent,
    getModelOptions, getProviderStatusClass, getProviderStatusText,
    getDiscussionTitle, downloadDoc
  }
}
