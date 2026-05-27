<template>
  <div>
    <!-- 欢迎区域 -->
    <div class="text-center mb-12">
      <h2 class="text-4xl font-bold text-teal-900 mb-4">🦄 獬豸</h2>
      <p class="text-xl text-teal-700 mb-2">基于多智能体协作需求扩展推演与开发文档生成系统</p>
      <p class="text-teal-600">让多个AI辩论，生成更可靠的开发文档</p>
    </div>

    <!-- 统计卡片 -->
    <div class="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
      <div class="card p-6">
        <div class="flex items-center">
          <span class="text-3xl mr-4">📊</span>
          <div>
            <p class="text-sm text-teal-700">总项目数</p>
            <p class="text-2xl font-bold text-teal-900">{{ projects.length }}</p>
          </div>
        </div>
      </div>
      <div class="card p-6">
        <div class="flex items-center">
          <span class="text-3xl mr-4">✅</span>
          <div>
            <p class="text-sm text-teal-700">已完成</p>
            <p class="text-2xl font-bold text-teal-900">{{ completedProjects }}</p>
          </div>
        </div>
      </div>
      <div class="card p-6">
        <div class="flex items-center">
          <span class="text-3xl mr-4">🪙</span>
          <div>
            <p class="text-sm text-teal-700">总Token消耗</p>
            <p class="text-2xl font-bold text-teal-900">{{ formatNumber(globalTokens) }}</p>
          </div>
        </div>
      </div>
      <div class="card p-6">
        <div class="flex items-center">
          <span class="text-3xl mr-4">🤖</span>
          <div>
            <p class="text-sm text-teal-700">可用AI</p>
            <p class="text-2xl font-bold text-teal-900">{{ availableProviders.length }}</p>
          </div>
        </div>
      </div>
    </div>

    <!-- 操作按钮 -->
    <div class="flex justify-center space-x-4 mb-12">
      <button @click="$emit('create-project')" class="btn-primary text-lg px-8 py-3">
        ➕ 创建新项目
      </button>
      <button @click="$emit('open-provider-config')" class="btn-secondary text-lg px-8 py-3">
        🤖 配置AI提供商
      </button>
    </div>

    <!-- 历史项目列表 -->
    <div class="mb-8">
      <h3 class="text-xl font-semibold text-teal-800 mb-4">📋 历史项目</h3>
      <div v-if="loading" class="text-center py-8 text-teal-600">加载中...</div>
      <div v-else-if="projects.length === 0" class="text-center py-12 card">
        <p class="text-teal-600 text-lg mb-4">暂无项目</p>
        <button @click="$emit('create-project')" class="btn-primary">创建第一个项目</button>
      </div>
      <div v-else class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        <div
          v-for="project in projects"
          :key="project.id"
          class="card-hover p-6 cursor-pointer"
          @click="$emit('select-project', project)"
        >
          <div class="flex items-start justify-between mb-3">
            <h4 class="font-semibold text-teal-800 text-lg">{{ project.name }}</h4>
            <span :class="getStatusClass(project.status)">
              {{ getStatusText(project.status) }}
            </span>
          </div>
          <p class="text-orange-500 text-sm line-clamp-2 mb-4">{{ project.global_context }}</p>
          <div class="flex items-center justify-between text-xs text-orange-700">
            <span>{{ formatDate(project.created_at) }}</span>
            <button @click.stop="$emit('delete-project', project.id)" class="text-red-400 hover:text-red-300">🗑️</button>
          </div>
        </div>
      </div>
    </div>

    <!-- 全局Token统计 -->
    <div v-if="globalTokenStats.length > 0">
      <h3 class="text-xl font-semibold text-teal-800 mb-4">🪙 Token消耗统计</h3>
      <div class="card p-6">
        <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div v-for="stat in globalTokenStats" :key="stat.provider_name" class="p-4 bg-teal-50 rounded-lg">
            <p class="text-sm text-teal-700">{{ stat.provider_name }}</p>
            <p class="text-xl font-bold text-teal-900">{{ formatNumber(stat.total_tokens) }}</p>
            <p class="text-xs text-orange-700">{{ stat.operations }} 次调用</p>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useHelpers } from '../composables/useHelpers.js'

const props = defineProps({
  projects: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  globalTokens: { type: Number, default: 0 },
  globalTokenStats: { type: Array, default: () => [] },
  availableProviders: { type: Array, default: () => [] }
})

defineEmits(['create-project', 'open-provider-config', 'select-project', 'delete-project'])

const { formatNumber, formatDate, getStatusClass, getStatusText } = useHelpers()

const completedProjects = computed(() => props.projects.filter(p => p.status === 'completed').length)
</script>
