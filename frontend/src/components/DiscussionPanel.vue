<template>
  <section class="flex-1 min-w-0 min-h-0 flex flex-col">
    <!-- 文档预览 -->
    <div v-if="selectedDoc" class="card flex-1 flex flex-col min-h-0 overflow-hidden">
      <div class="flex items-center justify-between p-4 border-b border-slate-200 flex-shrink-0">
        <h2 class="text-xl font-bold text-teal-800">{{ selectedDoc.title }}</h2>
        <div class="flex items-center space-x-2">
          <button @click="downloadDoc(selectedDoc)" class="btn-primary text-sm">📥 下载MD</button>
          <button @click="$emit('close-doc')" class="text-slate-500 hover:text-slate-700">✕</button>
        </div>
      </div>
      <div class="flex-1 overflow-y-auto p-6 min-h-0">
        <div class="prose max-w-none text-sm" v-html="renderMarkdown(selectedDoc.content)"></div>
      </div>
      <!-- 局部优化输入 -->
      <div class="p-4 border-t border-slate-200 flex-shrink-0">
        <div class="flex items-center space-x-2">
          <textarea
            v-model="docOptimizeInput"
            class="input flex-1 resize-none overflow-y-auto max-h-16 text-sm"
            rows="2"
            placeholder="输入优化想法（会联动相关文档）..."
          ></textarea>
          <button
            @click="handleDocOptimize"
            class="btn-primary text-sm whitespace-nowrap"
            :disabled="!docOptimizeInput.trim()"
          >
            🔧 优化此文档
          </button>
        </div>
      </div>
    </div>

    <!-- 讨论区 -->
    <div v-else class="card flex-1 flex flex-col min-h-0 overflow-hidden">
      <div class="p-4 border-b border-slate-200">
        <div class="flex items-center justify-between">
          <div>
            <h2 class="font-semibold text-teal-800">
              {{ getDiscussionTitle(selectedUnit, currentProject) }}
            </h2>
            <p v-if="currentPhase" class="text-xs text-orange-500 mt-1">{{ currentPhase }}</p>
            <p v-if="selectedUnit" class="text-xs text-slate-500 mt-1">
              状态: {{ getStatusText(selectedUnit.status) }} |
              创建时间: {{ formatDate(selectedUnit.created_at) }} |
              {{ selectedUnit.status === 'pending' ? '等待开始讨论' : selectedUnit.status === 'discussing' ? '正在讨论中' : '讨论已完成' }}
            </p>
            <p v-if="currentProject?.status === 'expanding'" class="text-xs text-blue-600 mt-1">
              💡 Leader正在扩展需求，请等待完成
            </p>
          </div>
          <div class="flex items-center space-x-2">
          </div>
        </div>
      </div>

      <div class="flex-1 overflow-y-auto p-4 space-y-4 discussion-scroll">
        <!-- 显示选中单元的讨论内容（合并 unitMessages 与最新的用户输入，按时间排序去重） -->
        <div v-if="selectedUnit && combinedUnitMessages.length > 0">
          <div v-for="(msg, index) in combinedUnitMessages" :key="'unit-'+index"
               class="flex items-start space-x-3"
               :class="msg.role === 'User' ? 'flex-row-reverse space-x-reverse' : ''">
            <div class="w-10 h-10 rounded-full flex items-center justify-center text-lg flex-shrink-0" :class="msg.role === 'User' ? 'bg-green-600' : getAvatarClass(msg.role)">
              {{ msg.role === 'User' ? '👤' : getRoleIcon(msg.role) }}
            </div>
            <div class="flex-1 min-w-0">
              <div class="flex items-center space-x-2 mb-1" :class="msg.role === 'User' ? 'flex-row-reverse space-x-reverse' : ''">
                <span class="text-sm font-medium" :class="msg.role === 'User' ? 'text-green-700' : getRoleNameClass(msg.role)">{{ msg.role }}</span>
                <span v-if="msg.provider_name && msg.role !== 'User'" class="text-xs text-orange-600">({{ msg.provider_name }})</span>
                <span class="text-xs text-slate-400">{{ formatTime(msg.created_at) }}</span>
              </div>
              <div class="p-3 rounded-lg" :class="msg.role === 'User' ? 'bg-green-50 border border-green-200' : getBubbleClass(msg.role)">
                <p class="text-sm text-slate-700 whitespace-pre-wrap">{{ msg.content }}</p>
              </div>
            </div>
          </div>
        </div>

        <!-- 选中单元但无讨论内容 -->
        <div v-else-if="selectedUnit && combinedUnitMessages.length === 0" class="flex flex-col items-center justify-center py-12 text-slate-400">
          <div class="animate-pulse text-3xl mb-3">💬</div>
          <p class="text-sm text-slate-500">等待讨论开始...</p>
        </div>

        <!-- 未选中单元时显示空状态提示 -->
        <div v-else class="flex flex-col items-center justify-center py-16 text-slate-400">
          <span class="text-5xl mb-4">💬</span>
          <p class="text-sm text-slate-500">请从左侧选择一个讨论单元查看内容</p>
          <p v-if="isAgentThinking" class="text-xs text-teal-600 mt-3 animate-pulse">
            {{ thinkingRole }} 正在思考中...
          </p>
        </div>
      </div>

      <!-- 用户输入 -->
      <div class="p-4 border-t border-slate-200">
        <!-- AI 调用失败提示：自动重试用尽，等待用户选择重试或跳过 -->
        <div v-if="aiCallFailed" class="mb-3 p-3 rounded-lg bg-red-50 border border-red-200">
          <div class="flex items-start space-x-2 mb-2">
            <span class="text-red-600 text-lg flex-shrink-0">⚠️</span>
            <div class="flex-1 min-w-0">
              <p class="text-sm font-medium text-red-800">
                {{ aiCallFailed.role }}{{ aiCallFailed.provider_name ? ` (${aiCallFailed.provider_name})` : '' }} 调用失败
              </p>
              <p class="text-xs text-red-600 mt-1 break-all">{{ aiCallFailed.error || '已自动重试 3 次仍失败' }}</p>
              <p class="text-xs text-slate-500 mt-1">流程已暂停，重试不会消耗本轮，跳过则继续后续步骤。</p>
            </div>
          </div>
          <div class="flex items-center space-x-2">
            <button @click="$emit('retry-ai')" class="btn-primary text-xs px-3 py-1">🔄 重新分析</button>
            <button @click="$emit('skip-ai')" class="btn-outline text-xs px-3 py-1">⏭️ 跳过本次</button>
          </div>
        </div>

        <div class="space-y-3">
          <div class="flex items-center space-x-2">
            <textarea
              v-model="userInput"
              @keydown.enter.exact.prevent="handleSend"
              class="input flex-1 resize-none overflow-y-auto max-h-20"
              rows="2"
              placeholder="输入您的指导意见或问题... (Enter发送)"
              :disabled="!wsConnected && !usePolling"
            ></textarea>
            <button @click="handleSend" class="btn-primary text-sm" :disabled="!userInput.trim() || (!wsConnected && !usePolling)">
              📤 发送
            </button>
            <button
              @click="$emit('interrupt')"
              class="btn-danger text-sm"
              :disabled="!isAgentThinking"
              v-if="isAgentThinking"
            >
              ⏹️ 打断
            </button>
          </div>
          <div class="text-xs text-slate-500">
            💡 您可以提供指导意见、提出问题或直接参与讨论来影响AI团队的方向
          </div>
        </div>
      </div>

      <!-- 控制台 -->
      <div v-if="interventionRequired" class="p-4 border-t border-slate-200 bg-teal-50">
        <div class="flex items-center justify-between mb-3">
          <div class="flex items-center space-x-2">
            <span class="text-teal-600">⚠️</span>
            <span class="text-sm font-medium text-teal-700">需要人类干预</span>
          </div>
        </div>
        <div class="grid grid-cols-1 gap-2">
          <button @click="$emit('resolve', 'adopt_a')" class="btn-secondary text-sm">
            ✅ 采纳A方案
          </button>
          <button @click="$emit('resolve', 'adopt_b')" class="btn-secondary text-sm">
            ✅ 采纳B方案
          </button>
          <button @click="$emit('resolve', 'merge')" class="btn-secondary text-sm">
            🔄 合并方案
          </button>
          <button @click="$emit('resolve', 'continue_discussion')" class="btn-outline text-sm">
            💬 继续讨论
          </button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useHelpers } from '../composables/useHelpers.js'

const props = defineProps({
  currentProject: { type: Object, default: null },
  selectedUnit: { type: Object, default: null },
  selectedDoc: { type: Object, default: null },
  messages: { type: Array, default: () => [] },
  unitMessages: { type: Array, default: () => [] },
  userMessages: { type: Array, default: () => [] },
  allMessages: { type: Array, default: () => [] },
  isAgentThinking: { type: Boolean, default: false },
  thinkingRole: { type: String, default: '' },
  currentPhase: { type: String, default: '' },
  interventionRequired: { type: Boolean, default: false },
  wsConnected: { type: Boolean, default: false },
  usePolling: { type: Boolean, default: false },
  aiCallFailed: { type: Object, default: null }
})

const emit = defineEmits(['send-message', 'interrupt', 'resolve', 'close-doc', 'retry-ai', 'skip-ai', 'optimize-doc'])

const {
  formatTime, formatDate, renderMarkdown, scrollToBottom, downloadDoc,
  getStatusText, getAvatarClass, getRoleIcon, getRoleNameClass, getBubbleClass,
  getDiscussionTitle
} = useHelpers()

const userInput = ref('')
const docOptimizeInput = ref('')

// 合并选中单元的消息和用户实时输入，按时间排序、按 content 去重
// 解决：在选中单元（如「需求扩展」qa_unit）时，用户发送的消息只 push 到 userMessages，
// 不会出现在 unitMessages，必须重新点单元才能从 DB 拉到的体验问题。
const combinedUnitMessages = computed(() => {
  if (!props.selectedUnit) return []
  const base = props.unitMessages || []
  const baseUserContents = new Set(
    base.filter(m => m.role === 'User').map(m => m.content)
  )
  // 只合并属于当前选中单元的用户消息（按 unit_id 匹配）
  const extras = (props.userMessages || [])
    .filter(um => um.unit_id === props.selectedUnit.id && !baseUserContents.has(um.content))
    .map(um => ({
      role: 'User',
      content: um.content,
      provider_name: '',
      created_at: um.created_at,
      unit_id: props.selectedUnit.id
    }))
  return [...base, ...extras].sort(
    (a, b) => new Date(a.created_at || 0) - new Date(b.created_at || 0)
  )
})

const leaderMessages = computed(() =>
  props.messages.filter(m => m.role === 'Leader' || m.role?.includes('Leader'))
)

const requirementMessages = computed(() =>
  props.userMessages.filter(m => m.mode === 'requirement')
)

// 合并Leader消息和用户消息，按时间排序（需求扩展阶段用）
const expandMessages = computed(() => {
  const combined = [
    ...leaderMessages.value.map(msg => ({ ...msg, isUser: false })),
    ...requirementMessages.value.map(msg => ({ ...msg, isUser: true }))
  ]
  return combined.sort((a, b) => {
    const timeA = new Date(a.created_at || 0).getTime()
    const timeB = new Date(b.created_at || 0).getTime()
    return timeA - timeB
  })
})

function handleSend() {
  if (!userInput.value.trim()) return
  emit('send-message', userInput.value.trim())
  userInput.value = ''
  scrollToBottom()
}

function handleDocOptimize() {
  if (!docOptimizeInput.value.trim() || !props.selectedDoc) return
  emit('optimize-doc', { docId: props.selectedDoc.id, feedback: docOptimizeInput.value.trim() })
  docOptimizeInput.value = ''
}
</script>
