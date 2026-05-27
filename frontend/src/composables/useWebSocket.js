import { ref } from 'vue'

export function useWebSocket() {
  const wsConnected = ref(false)
  const isAgentThinking = ref(false)
  const thinkingRole = ref('')
  const currentPhase = ref('')
  const messages = ref([])
  const unitMessages = ref([])
  const userMessages = ref([])
  const interventionRequired = ref(false)
  const usePolling = ref(false)
  // AI 调用失败状态：自动重试用尽后由后端推送，UI 据此展示「重新分析 / 跳过」按钮
  const aiCallFailed = ref(null)  // { role, provider_name, unit_id, error } | null

  let ws = null
  let pollingInterval = null
  let wsConnectionAttempts = 0

  // 外部回调（由 App.vue 注入）
  let onStateChange = null
  let onUnitCreated = null
  let onDocumentGenerated = null
  let onStageCompleted = null
  let onProjectCompleted = null

  function setCallbacks(callbacks) {
    onStateChange = callbacks.onStateChange || null
    onUnitCreated = callbacks.onUnitCreated || null
    onDocumentGenerated = callbacks.onDocumentGenerated || null
    onStageCompleted = callbacks.onStageCompleted || null
    onProjectCompleted = callbacks.onProjectCompleted || null
  }

  function handleWsMessage(data, scrollToBottom) {
    switch (data.type) {
      case 'STREAM_TOKEN': {
        let existingMessage = messages.value.find(msg =>
          msg.role === data.role &&
          msg.provider_name === data.provider_name &&
          msg.unit_id === data.unit_id &&
          msg.streaming === true
        )

        if (existingMessage) {
          existingMessage.content += data.token
          existingMessage.updated_at = new Date().toISOString()
        } else {
          const newMessage = {
            role: data.role,
            content: data.token,
            provider_name: data.provider_name,
            unit_id: data.unit_id,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
            streaming: true
          }
          messages.value.push(newMessage)
        }

        // 同步更新单元消息
        if (data.unit_id) {
          let unitMsg = unitMessages.value.find(msg =>
            msg.role === data.role &&
            msg.provider_name === data.provider_name &&
            msg.unit_id === data.unit_id &&
            msg.streaming === true
          )
          if (unitMsg) {
            const mainMsg = messages.value.find(msg =>
              msg.role === data.role &&
              msg.provider_name === data.provider_name &&
              msg.unit_id === data.unit_id &&
              msg.streaming === true
            )
            if (mainMsg) {
              unitMsg.content = mainMsg.content
              unitMsg.updated_at = mainMsg.updated_at
            }
          } else {
            // 新增：unitMessages 中没有对应的 streaming 消息时主动 push
            unitMessages.value.push({
              role: data.role,
              content: data.token,
              provider_name: data.provider_name,
              unit_id: data.unit_id,
              created_at: new Date().toISOString(),
              updated_at: new Date().toISOString(),
              streaming: true
            })
          }
        }

        if (scrollToBottom) scrollToBottom()
        break
      }

      case 'STREAM_COMPLETE': {
        const completedMessage = messages.value.find(msg =>
          msg.role === data.role &&
          msg.provider_name === data.provider_name &&
          msg.unit_id === data.unit_id &&
          msg.streaming === true
        )
        if (completedMessage) {
          completedMessage.streaming = false
          completedMessage.completed_at = new Date().toISOString()
        }

        if (data.unit_id) {
          const unitMsg = unitMessages.value.find(msg =>
            msg.role === data.role &&
            msg.provider_name === data.provider_name &&
            msg.unit_id === data.unit_id &&
            msg.streaming === true
          )
          if (unitMsg) {
            unitMsg.streaming = false
            unitMsg.completed_at = new Date().toISOString()
          }
        }
        break
      }

      case 'AGENT_THINKING':
        isAgentThinking.value = true
        thinkingRole.value = data.role
        if (scrollToBottom) scrollToBottom()
        break

      case 'PHASE_CHANGE':
        isAgentThinking.value = false
        currentPhase.value = data.message || data.phase
        if (onStateChange) onStateChange(data.phase, 'phase')
        break

      case 'STATE_CHANGE':
        if (data.unit_id && data.status) {
          const unit = unitMessages.value.find(u => u.id === data.unit_id)
          // Unit status updates handled by parent
        }
        if (onStateChange) onStateChange(data.project_status || data.status, 'state', data)
        break

      case 'UNIT_CREATED':
        if (onUnitCreated) onUnitCreated(data.unit)
        break

      case 'DOCUMENT_GENERATED':
        if (onDocumentGenerated) onDocumentGenerated(data.document)
        break

      case 'INTERVENTION_REQUIRED':
        interventionRequired.value = true
        break

      case 'STAGE_COMPLETED':
        currentPhase.value = data.message || ''
        isAgentThinking.value = false
        if (onStageCompleted) onStageCompleted(data.stage)
        break

      case 'AI_CALL_FAILED':
        // 后端 AI 调用自动重试用尽，挂起等待用户决策
        isAgentThinking.value = false
        aiCallFailed.value = {
          role: data.role,
          provider_name: data.provider_name,
          unit_id: data.unit_id || null,
          error: data.error || ''
        }
        break

      case 'PROJECT_COMPLETED':
        if (onProjectCompleted) onProjectCompleted()
        break

      case 'user_intervention': {
        // Deduplicate: check if message already exists (by content and recent time)
        const now = new Date()
        const exists = userMessages.value.some(msg =>
          msg.role === 'User' && msg.content === data.content &&
          (now - new Date(msg.created_at)) < 10000  // within 10 seconds
        )
        if (!exists) {
          userMessages.value.push({
            role: 'User',
            content: data.content,
            provider_name: '',
            mode: data.action === 'requirement' ? 'requirement' : 'guidance',
            unit_id: data.unit_id || null,
            created_at: now.toISOString()
          })
        }
        if (scrollToBottom) scrollToBottom()
        break
      }
    }
  }

  function connectWebSocket(projectId, scrollToBottom, currentViewRef, currentProjectRef) {
    if (ws) {
      ws.close()
      ws = null
    }

    if (pollingInterval) {
      clearInterval(pollingInterval)
      pollingInterval = null
    }

    wsConnectionAttempts++

    if (wsConnectionAttempts > 3) {
      console.log('WebSocket连接失败次数过多，切换到轮询模式')
      usePolling.value = true
      startPolling(projectId, scrollToBottom, currentViewRef, currentProjectRef)
      return
    }

    const wsUrl = `ws://${window.location.host}/ws/projects/${projectId}`

    try {
      ws = new WebSocket(wsUrl)

      const connectionTimeout = setTimeout(() => {
        if (ws && ws.readyState === WebSocket.CONNECTING) {
          ws.close()
          wsConnected.value = false
          startPolling(projectId, scrollToBottom, currentViewRef, currentProjectRef)
        }
      }, 10000)

      ws.onopen = () => {
        clearTimeout(connectionTimeout)
        wsConnected.value = true
        wsConnectionAttempts = 0
        usePolling.value = false

        const heartbeat = setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'ping' }))
          } else {
            clearInterval(heartbeat)
          }
        }, 30000)
      }

      ws.onclose = (event) => {
        clearTimeout(connectionTimeout)
        wsConnected.value = false

        if (currentViewRef.value === 'project' && currentProjectRef.value?.id === projectId) {
          let reconnectDelay = event.code === 1006 ? 5000 : event.code === 1000 ? 1000 : 3000
          setTimeout(() => {
            if (currentViewRef.value === 'project' && currentProjectRef.value?.id === projectId) {
              connectWebSocket(projectId, scrollToBottom, currentViewRef, currentProjectRef)
            }
          }, reconnectDelay)
        }
      }

      ws.onerror = () => {
        clearTimeout(connectionTimeout)
        wsConnected.value = false
        if (currentViewRef.value === 'project' && currentProjectRef.value?.id === projectId) {
          startPolling(projectId, scrollToBottom, currentViewRef, currentProjectRef)
        }
      }

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data)
          if (data.type === 'pong') return
          handleWsMessage(data, scrollToBottom)
        } catch (e) {
          console.error('WebSocket消息解析失败:', e)
        }
      }
    } catch (error) {
      wsConnected.value = false
      startPolling(projectId, scrollToBottom, currentViewRef, currentProjectRef)
    }
  }

  function startPolling(projectId, scrollToBottom, currentViewRef, currentProjectRef) {
    if (pollingInterval) clearInterval(pollingInterval)

    usePolling.value = true
    wsConnected.value = true

    async function poll() {
      try {
        const projectResponse = await fetch(`/api/projects/${projectId}`)
        if (projectResponse.ok) {
          const project = await projectResponse.json()
          if (onStateChange && project.status !== currentProjectRef.value?.status) {
            onStateChange(project.status, 'poll_state')
          }
        } else if (projectResponse.status === 404) {
          // Project not found, stop polling and redirect to home
          clearInterval(pollingInterval)
          pollingInterval = null
          usePolling.value = false
          wsConnected.value = false
          window.location.hash = '#/'
        }
      } catch (e) {
        console.error('Polling error:', e)
      }
    }

    poll()
    pollingInterval = setInterval(() => {
      if (currentViewRef.value === 'project' && currentProjectRef.value?.id === projectId) {
        poll()
      } else {
        clearInterval(pollingInterval)
        pollingInterval = null
      }
    }, 3000)
  }

  function sendMessage(content, action = 'user_guidance', unitId = null) {
    if (!content.trim() || (!wsConnected.value && !usePolling.value)) return

    const messageMode = action === 'requirement' ? 'requirement' : 'guidance'

    if (ws && wsConnected.value) {
      ws.send(JSON.stringify({
        type: 'user_input',
        content,
        action,
        unit_id: unitId || null
      }))
      // Don't push locally when WebSocket is connected - server will broadcast back
    } else {
      // Only push locally when WebSocket is not connected (fallback)
      userMessages.value.push({
        role: 'User',
        content,
        provider_name: '',
        mode: messageMode,
        unit_id: unitId || null,
        created_at: new Date().toISOString()
      })
    }
  }

  function sendComplete() {
    if (!wsConnected.value && !usePolling.value) return

    if (ws && wsConnected.value) {
      ws.send(JSON.stringify({
        type: 'user_input',
        content: '',
        action: 'complete'
      }))
    }
  }

  function interruptAI() {
    if (!isAgentThinking.value) return

    if (ws && wsConnected.value) {
      ws.send(JSON.stringify({ type: 'interrupt', action: 'stop_generation' }))
    }

    isAgentThinking.value = false
    thinkingRole.value = ''

    userMessages.value.push({
      role: 'System',
      content: '⏹️ 已打断AI输出，您可以输入新的指导意见',
      provider_name: '',
      mode: 'system',
      created_at: new Date().toISOString()
    })
  }

  function disconnect() {
    if (ws) {
      ws.close()
      ws = null
    }
    if (pollingInterval) {
      clearInterval(pollingInterval)
      pollingInterval = null
    }
    wsConnected.value = false
  }

  function clearMessages() {
    messages.value = []
    unitMessages.value = []
    userMessages.value = []
    interventionRequired.value = false
    currentPhase.value = ''
    isAgentThinking.value = false
    thinkingRole.value = ''
    aiCallFailed.value = null
  }

  return {
    wsConnected,
    isAgentThinking,
    thinkingRole,
    currentPhase,
    messages,
    unitMessages,
    userMessages,
    interventionRequired,
    usePolling,
    aiCallFailed,
    setCallbacks,
    connectWebSocket,
    sendMessage,
    sendComplete,
    interruptAI,
    disconnect,
    clearMessages,
    handleWsMessage
  }
}
