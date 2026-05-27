<template>
  <aside class="w-full lg:w-80 flex-shrink-0 overflow-y-auto scrollbar-hidden min-h-0">
    <!-- 项目进度流程图 -->
    <div class="card p-4 mb-4">
      <h3 class="font-semibold text-teal-800 mb-3">项目进度</h3>
      <div class="space-y-2">
        <div v-for="(step, index) in progressSteps" :key="step.id" class="flex items-center p-2 rounded-lg"
             :class="getStepBackgroundClass(step.id, currentProject?.status)">
          <div class="flex items-center justify-center w-8 h-8 rounded-full text-sm font-medium mr-3 flex-shrink-0"
               :class="getStepClass(step.id, currentProject?.status)">
            <span v-if="isStepCompleted(step.id, currentProject?.status)">✓</span>
            <span v-else-if="isStepCurrent(step.id, currentProject?.status)">{{ index + 1 }}</span>
            <span v-else class="text-slate-400">{{ index + 1 }}</span>
          </div>
          <div class="flex-1 min-w-0">
            <p class="text-sm font-medium" :class="getStepTextClass(step.id, currentProject?.status)">
              {{ step.title }}
            </p>
            <p class="text-xs" :class="getStepDescriptionClass(step.id, currentProject?.status)">
              {{ step.description }}
            </p>
          </div>
        </div>
      </div>
    </div>

    <div class="card p-4 mb-4">
      <h3 class="font-semibold text-teal-800 mb-2">{{ currentProject?.name }}</h3>
      <p class="text-sm text-teal-600 mb-2">{{ getPhaseText(currentProject, currentPhase) }}</p>
      <div class="text-xs text-orange-600 mb-4 p-2 bg-orange-50 rounded">
        <span class="font-medium">当前进度：</span>{{ currentPhase || getCurrentProgressText(currentProject) }}
      </div>

      <!-- 按钮区域 -->
      <div class="grid grid-cols-1 gap-2">
        <!-- 开始 -->
        <button v-if="currentProject?.status === 'init' || currentProject?.status === 'error'"
                @click="$emit('start')"
                class="btn-primary w-full">
          ▶️ 开始扩展需求
        </button>

        <!-- 需求扩展反馈阶段 -->
        <div v-if="currentProject?.status === 'expand_feedback'" class="space-y-2">
          <p class="text-xs text-blue-600">请查看右侧讨论区并反馈</p>
          <textarea v-model="requirementFeedback" class="input w-full h-20 text-sm" placeholder="输入你的反馈：确认、修正或补充..."></textarea>
          <div class="flex space-x-2">
            <button @click="handleSubmitFeedback" class="btn-primary flex-1 text-sm" :disabled="!requirementFeedback.trim()">
              📝 提交反馈
            </button>
            <button @click="$emit('skip-feedback')" class="btn-outline flex-1 text-sm">
              ✅ 直接确认
            </button>
          </div>
        </div>

        <!-- 讨论中：显示进度 -->
        <div v-if="currentProject?.status === 'discussing'" class="space-y-2">
          <div class="text-xs text-teal-600 bg-teal-50 p-2 rounded">
            <div class="flex items-center justify-between mb-1">
              <span class="font-medium">讨论进度：{{ discussionCompletedCount }}/{{ discussionTotalCount }}</span>
            </div>
            <div v-if="currentDiscussingUnit" class="mt-1 text-orange-600 truncate">
              ▶ 正在讨论：{{ currentDiscussingUnit.title }}
            </div>
          </div>
          <!-- 所有单元讨论完成时显示等待提示（Leader 还在生成总结） -->
          <div v-if="allUnitsCompleted && discussionTotalCount > 0"
               class="text-xs text-teal-600 bg-teal-50 p-2 rounded animate-pulse">
            ⏳ Leader 正在生成技术决策总结，请稍候...
          </div>
          <button @click="$emit('restart-phase')"
                  class="btn-outline w-full text-sm text-orange-600 border-orange-300 hover:bg-orange-50">
            🔄 重新开始当前阶段
          </button>
        </div>

        <!-- 讨论完成：生成技术文档 -->
        <div v-if="currentProject?.status === 'discussed'" class="space-y-2">
          <button @click="$emit('resume')"
                  class="btn-primary w-full">
            📄 生成技术文档
          </button>
          <button @click="$emit('restart-phase')"
                  class="btn-outline w-full text-sm text-orange-600 border-orange-300 hover:bg-orange-50">
            🔄 重新开始当前阶段
          </button>
        </div>

        <!-- 文档生成完成：优化或完成 -->
        <div v-if="currentProject?.status === 'generated'" class="space-y-2">
          <textarea v-model="optimizeFeedback" class="input w-full h-20 text-sm" placeholder="输入优化建议（可选）..."></textarea>
          <div class="flex space-x-2">
            <button @click="$emit('optimize', optimizeFeedback)" class="btn-primary flex-1 text-sm">
              🔧 优化文档
            </button>
            <button @click="$emit('complete')" class="btn-outline flex-1 text-sm">
              ✅ 完成项目
            </button>
          </div>
          <button @click="$emit('global-optimize')"
                  class="btn-outline w-full text-sm text-teal-600 border-teal-300 hover:bg-teal-50">
            🔄 全局一致性检查
          </button>
          <button @click="$emit('restart-phase')"
                  class="btn-outline w-full text-sm text-orange-600 border-orange-300 hover:bg-orange-50">
            🔄 重新开始当前阶段
          </button>
        </div>

        <!-- 暂停 -->
        <button v-if="['discussing', 'generating', 'optimizing'].includes(currentProject?.status)"
                @click="$emit('pause')"
                class="btn-outline w-full text-sm">
          ⏸️ 暂停
        </button>

        <!-- 暂停后继续 -->
        <button v-if="currentProject?.status === 'paused'"
                @click="$emit('resume')"
                class="btn-primary w-full">
          ▶️ 继续
        </button>

        <!-- 进入下一阶段：仅需求扩展和优化迭代 -->
        <button v-if="['expanding', 'expand_feedback'].includes(currentProject?.status)"
                @click="$emit('resume')"
                class="btn-outline w-full text-sm">
          ⏭️ 进入下一阶段
        </button>

        <!-- 优化迭代中的进入下一阶段 -->
        <button v-if="['optimize', 'optimizing'].includes(currentProject?.status)"
                @click="$emit('complete')"
                class="btn-outline w-full text-sm">
          ⏭️ 跳过优化，完成项目
        </button>

        <!-- 项目完成 -->
        <div v-if="currentProject?.status === 'completed'" class="space-y-2">
          <div class="text-center py-2 text-green-600 bg-green-50 rounded">
            <span class="text-lg">🎉</span>
            <p class="text-sm font-medium mt-1">项目已完成</p>
          </div>
          <button @click="$emit('restart')" class="btn-outline w-full text-sm">
            🔄 重新开始整个项目
          </button>
          <div class="text-xs text-slate-500 text-center">或回到某个阶段：</div>
          <div class="grid grid-cols-2 gap-1">
            <button @click="$emit('restart')" class="btn-outline text-xs py-1">需求扩展</button>
            <button @click="$emit('restart')" class="btn-outline text-xs py-1">群聊讨论</button>
            <button @click="$emit('restart')" class="btn-outline text-xs py-1">文档生成</button>
            <button @click="$emit('restart')" class="btn-outline text-xs py-1">优化迭代</button>
          </div>
        </div>

        <!-- 重新开始（非完成状态） -->
        <button v-if="!['init', 'completed'].includes(currentProject?.status)"
                @click="$emit('restart')"
                class="btn-danger w-full text-sm mt-2">
          🔄 重新开始
        </button>
      </div>
    </div>

    <!-- Tab切换 -->
    <div class="card overflow-hidden">
      <div class="flex border-b border-teal-200">
        <button
          v-for="tab in tabs"
          :key="tab.id"
          @click.stop="$emit('switch-tab', tab.id)"
          class="flex-1 py-3 text-sm font-medium transition-colors cursor-pointer relative z-10"
          :class="activeTab === tab.id ? 'text-teal-600 border-b-2 border-teal-600 bg-teal-50' : 'text-slate-500 hover:text-teal-700'"
        >
          {{ tab.icon }} {{ tab.label }}
        </button>
      </div>

      <!-- 讨论单元列表 -->
      <div v-if="activeTab === 'units'" class="p-4 max-h-96 overflow-y-auto">
        <div v-if="units.length === 0" class="text-center py-4 text-orange-700">暂无讨论单元</div>
        <div
          v-for="unit in units"
          :key="unit.id"
          class="p-3 mb-2 rounded-lg cursor-pointer transition-colors"
          :class="selectedUnit?.id === unit.id ? 'bg-teal-100 border border-teal-400' : 'bg-slate-50 hover:bg-slate-100'"
          @click="$emit('select-unit', unit)"
        >
          <div class="flex items-center justify-between">
            <div class="flex items-center space-x-2 flex-1 min-w-0">
              <span>{{ getStatusIcon(unit.status) }}</span>
              <span class="text-sm text-teal-700 truncate">{{ unit.title }}</span>
            </div>
            <div class="flex items-center space-x-1 flex-shrink-0 ml-2">
              <button
                v-if="unit.status === 'discussing' || unit.status === 'pending'"
                @click.stop="$emit('continue-unit', unit)"
                class="text-xs text-teal-600 hover:text-teal-800 px-1"
                title="继续讨论"
              >▶️</button>
              <button
                v-if="unit.status !== 'pending'"
                @click.stop="$emit('restart-unit', unit)"
                class="text-xs text-orange-500 hover:text-orange-700 px-1"
                title="重新讨论"
              >🔄</button>
            </div>
          </div>
        </div>
      </div>

      <!-- 文档列表 -->
      <div v-else-if="activeTab === 'docs'" class="p-4 max-h-96 overflow-y-auto">
        <div v-if="documents.length === 0" class="text-center py-4 text-orange-700">暂无文档</div>
        <template v-else>
          <div
            v-for="doc in documents"
            :key="doc.id"
            class="p-3 mb-2 rounded-lg cursor-pointer bg-slate-50 hover:bg-slate-100"
            @click="$emit('select-doc', doc)"
          >
            <span class="text-sm text-teal-700">📄 {{ doc.title }}</span>
          </div>
          <button @click="downloadAllDocs" class="btn-outline w-full text-sm mt-3">
            📥 下载全部文档
          </button>
        </template>
      </div>

      <!-- AI提供商列表 -->
      <div v-else-if="activeTab === 'providers'" class="p-4 max-h-96 overflow-y-auto">
        <div v-if="providers.length === 0" class="text-center py-4 text-orange-700">暂无AI提供商</div>
        <div v-for="provider in providers" :key="provider.id" class="p-3 mb-2 rounded-lg bg-slate-50">
          <div class="flex items-center justify-between">
            <div>
              <span class="text-sm font-medium text-teal-800">{{ provider.role_name }}</span>
              <span class="text-xs text-teal-600 ml-2">{{ provider.provider_name }}</span>
            </div>
            <span class="text-xs px-2 py-1 bg-teal-100 rounded">
              {{ provider.provider_type === 'api' ? '🔌' : '💻' }}
            </span>
          </div>
        </div>
      </div>

      <!-- Token统计 -->
      <div v-else-if="activeTab === 'tokens'" class="p-4">
        <div class="mb-3 space-y-2">
          <span class="text-sm font-medium text-teal-700 block">Token消耗统计</span>
          <button @click="$emit('refresh-tokens')" class="btn-outline text-xs w-full">🔄 手动刷新</button>
          <div class="flex items-center justify-between text-xs text-slate-500">
            <span>自动刷新: {{ autoRefreshEnabled ? '开启' : '关闭' }}</span>
            <button @click="toggleAutoRefresh" class="text-teal-600 hover:text-teal-800">
              {{ autoRefreshEnabled ? '关闭' : '开启' }}
            </button>
          </div>
        </div>

        <div v-if="tokenStats.length === 0" class="text-center py-4 text-orange-700">
          <p class="mb-2">暂无Token消耗记录</p>
          <button @click="$emit('refresh-tokens')" class="btn-outline text-xs">🔄 刷新统计</button>
        </div>
        <div v-else>
          <div v-for="stat in tokenStats" :key="stat.provider_name" class="p-3 mb-2 rounded-lg bg-slate-50">
            <div class="flex items-center justify-between mb-1">
              <p class="text-sm font-medium text-teal-700">{{ stat.provider_name }}</p>
              <span class="text-xs text-orange-600">{{ stat.operations || stat.call_count || 0 }} 次调用</span>
            </div>
            <p class="text-lg font-bold text-teal-800">{{ formatNumber(stat.total_tokens || stat.tokens || 0) }} tokens</p>
            <div class="flex items-center space-x-3 text-xs text-slate-500 mt-1">
              <span>输入: {{ formatNumber(stat.input_tokens || stat.prompt_tokens || 0) }}</span>
              <span>输出: {{ formatNumber(stat.output_tokens || stat.completion_tokens || 0) }}</span>
            </div>
          </div>
          <div class="mt-3 pt-3 border-t border-slate-200">
            <div class="text-xs text-slate-500 mb-2">
              最后更新: {{ lastTokenRefresh ? formatTime(lastTokenRefresh) : '未知' }}
            </div>
          </div>
        </div>
      </div>
    </div>
  </aside>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useHelpers } from '../composables/useHelpers.js'

const props = defineProps({
  currentProject: { type: Object, default: null },
  currentPhase: { type: String, default: '' },
  units: { type: Array, default: () => [] },
  documents: { type: Array, default: () => [] },
  providers: { type: Array, default: () => [] },
  tokenStats: { type: Array, default: () => [] },
  selectedUnit: { type: Object, default: null },
  activeTab: { type: String, default: 'units' }
})

const emit = defineEmits(['select-unit', 'select-doc', 'switch-tab', 'start', 'resume', 'pause', 'restart', 'restart-phase', 'submit-feedback', 'skip-feedback', 'refresh-tokens', 'optimize', 'complete', 'global-optimize', 'restart-unit', 'continue-unit'])

const {
  formatNumber, formatTime, getStatusIcon, getCurrentProgressText, getPhaseText,
  getStepBackgroundClass, getStepDescriptionClass, getStepClass, getStepTextClass,
  isStepCompleted, isStepCurrent
} = useHelpers()

const requirementFeedback = ref('')
const optimizeFeedback = ref('')
const autoRefreshEnabled = ref(false)
const lastTokenRefresh = ref(null)

const tabs = [
  { id: 'units', label: '讨论', icon: '📋' },
  { id: 'docs', label: '文档', icon: '📄' },
  { id: 'providers', label: 'AI', icon: '🤖' },
  { id: 'tokens', label: 'Token', icon: '🪙' }
]

const progressSteps = [
  { id: 'init', title: '项目初始化', description: '创建项目和配置AI' },
  { id: 'expanding', title: '需求扩展', description: 'Q&A式明确需求，生成需求描述' },
  { id: 'discussing', title: '群聊讨论', description: 'AI讨论+用户参与' },
  { id: 'generating', title: '文档生成', description: '生成前端/后端/API等技术文档' },
  { id: 'optimize', title: '优化迭代', description: '根据反馈优化文档' },
  { id: 'completed', title: '项目完成', description: '所有工作已完成' }
]

// 讨论进度统计
const discussionTotalCount = computed(() => props.units.length)
const discussionCompletedCount = computed(() =>
  props.units.filter(u => u.status === 'locked').length
)
const currentDiscussingUnit = computed(() =>
  props.currentProject?.status === 'discussing'
    ? props.units.find(u => u.status === 'discussing')
    : null
)
const allUnitsCompleted = computed(() =>
  props.units.length > 0 && props.units.every(u => u.status === 'locked')
)

function handleSubmitFeedback() {
  if (!requirementFeedback.value.trim()) return
  emit('submit-feedback', requirementFeedback.value.trim())
  requirementFeedback.value = ''
}

function downloadAllDocs() {
  // 合并所有文档为一个 Markdown 文件下载
  const combined = props.documents.map(doc =>
    `# ${doc.title}\n\n${doc.content}`
  ).join('\n\n---\n\n')

  const blob = new Blob([combined], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = `${props.currentProject?.name || '项目'}_全部文档.md`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

function toggleAutoRefresh() {
  autoRefreshEnabled.value = !autoRefreshEnabled.value
}
</script>
