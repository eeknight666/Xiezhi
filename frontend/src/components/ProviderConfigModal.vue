<template>
  <div class="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
    <div class="bg-white rounded-2xl p-8 w-full max-w-6xl shadow-xl border border-slate-200 max-h-[90vh] overflow-y-auto">
      <div class="flex items-center justify-between mb-6">
        <h2 class="text-2xl font-bold text-teal-900">🤖 AI提供商配置</h2>
        <button @click="$emit('close')" class="text-slate-400 hover:text-slate-600 text-2xl">&times;</button>
      </div>

      <!-- AI提供商配置表格 -->
      <div class="mb-8">
        <h3 class="text-lg font-medium text-teal-700 mb-4">AI提供商配置</h3>
        <div class="overflow-x-auto">
          <table class="w-full border-collapse border border-slate-300 rounded-lg">
            <thead>
              <tr class="bg-teal-50">
                <th class="border border-slate-300 px-3 py-3 text-left text-sm font-medium text-teal-700 w-32">提供商</th>
                <th class="border border-slate-300 px-3 py-3 text-left text-sm font-medium text-teal-700 w-64">API Key</th>
                <th class="border border-slate-300 px-3 py-3 text-left text-sm font-medium text-teal-700 w-36">模型选择</th>
                <th class="border border-slate-300 px-2 py-3 text-center text-sm font-medium text-teal-700 w-24">操作</th>
                <th class="border border-slate-300 px-3 py-3 text-center text-sm font-medium text-teal-700 w-16">状态</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="provider in apiProviders" :key="provider.name" class="hover:bg-slate-50">
                <td class="border border-slate-300 px-3 py-3">
                  <div class="flex items-center space-x-2">
                    <span class="font-medium text-teal-800">{{ provider.name }}</span>
                    <span class="text-xs text-orange-600">🔌 API</span>
                  </div>
                </td>
                <td class="border border-slate-300 px-3 py-3">
                  <div class="relative">
                    <input
                      :value="apiKeys[provider.name.toLowerCase()]"
                      @input="$emit('update:apiKeys', { ...apiKeys, [provider.name.toLowerCase()]: $event.target.value })"
                      :type="showApiKeys[provider.name.toLowerCase()] ? 'text' : 'password'"
                      class="input w-full text-sm pr-10"
                      :placeholder="`输入 ${provider.name} API Key`"
                    />
                    <button
                      type="button"
                      @click="$emit('toggle-key', provider.name.toLowerCase())"
                      class="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600"
                    >
                      {{ showApiKeys[provider.name.toLowerCase()] ? '👁️' : '🙈' }}
                    </button>
                  </div>
                </td>
                <td class="border border-slate-300 px-3 py-3">
                  <div class="space-y-2 w-full">
                    <select
                      :value="providerModels[provider.name.toLowerCase()]"
                      @change="handleModelChange(provider.name.toLowerCase(), $event.target.value)"
                      class="input w-full text-sm select-hide-arrow"
                    >
                      <option value="">默认模型</option>
                      <option v-for="model in getModelOptions(provider.name)" :key="model.value" :value="model.value">
                        {{ model.label }}
                      </option>
                      <option value="custom">自定义模型</option>
                    </select>
                    <input
                      v-if="providerModels[provider.name.toLowerCase()] === 'custom'"
                      :value="customModels[provider.name.toLowerCase()]"
                      @input="$emit('update:customModels', { ...customModels, [provider.name.toLowerCase()]: $event.target.value })"
                      class="input w-full text-sm"
                      placeholder="输入自定义模型名称"
                    />
                  </div>
                </td>
                <td class="border border-slate-300 px-2 py-3">
                  <div class="flex items-center justify-center space-x-1">
                    <button
                      @click="$emit('save-key', provider.name.toLowerCase())"
                      class="btn-primary text-xs px-2 py-1"
                      :disabled="!apiKeys[provider.name.toLowerCase()]"
                    >
                      保存
                    </button>
                    <button
                      @click="$emit('test-provider', provider)"
                      class="btn-outline text-xs px-2 py-1"
                      :disabled="provider.testing || !apiKeys[provider.name.toLowerCase()]"
                    >
                      {{ provider.testing ? '...' : '测试' }}
                    </button>
                  </div>
                </td>
                <td class="border border-slate-300 px-3 py-3 text-center">
                  <div class="flex flex-col items-center space-y-1">
                    <span :class="getProviderStatusClass(provider, apiKeys)">
                      {{ getProviderStatusText(provider, apiKeys) }}
                    </span>
                    <p v-if="provider.testResult" class="text-xs" :class="provider.testResult.success ? 'text-green-600' : 'text-red-600'">
                      {{ provider.testResult.message }}
                    </p>
                  </div>
                </td>
              </tr>
              <!-- CLI提供商行 -->
              <tr v-for="provider in cliProviders" :key="provider.name" class="hover:bg-slate-50">
                <td class="border border-slate-300 px-4 py-3">
                  <div class="flex items-center space-x-2">
                    <span class="font-medium text-teal-800">{{ provider.name }}</span>
                    <span class="text-xs text-blue-600">💻 CLI</span>
                  </div>
                </td>
                <td class="border border-slate-300 px-4 py-3 text-center text-slate-500">
                  <span class="text-sm">无需配置</span>
                </td>
                <td class="border border-slate-300 px-4 py-3 text-center text-slate-500">
                  <span class="text-sm">系统默认</span>
                </td>
                <td class="border border-slate-300 px-4 py-3">
                  <div class="flex items-center justify-center">
                    <button
                      @click="$emit('test-provider', provider)"
                      class="btn-outline text-xs px-3 py-1"
                      :disabled="provider.testing"
                    >
                      {{ provider.testing ? '检测中...' : '检测' }}
                    </button>
                  </div>
                </td>
                <td class="border border-slate-300 px-4 py-3 text-center">
                  <div class="flex flex-col items-center space-y-1">
                    <span :class="provider.available ? 'badge-green' : 'badge-red'">
                      {{ provider.available ? '可用' : '不可用' }}
                    </span>
                    <p v-if="provider.testResult" class="text-xs" :class="provider.testResult.success ? 'text-green-600' : 'text-red-600'">
                      {{ provider.testResult.message }}
                    </p>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>

      <!-- 自定义提供商 -->
      <div class="mb-6">
        <h3 class="text-lg font-medium text-teal-700 mb-4">自定义提供商</h3>
        <div class="border border-slate-300 rounded-lg p-4 bg-slate-50">
          <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4 mb-4">
            <div>
              <label class="block text-sm font-medium text-slate-700 mb-1">提供商名称</label>
              <input v-model="localCustomProvider.name" class="input w-full text-sm" placeholder="例：OpenAI" />
            </div>
            <div>
              <label class="block text-sm font-medium text-slate-700 mb-1">Base URL</label>
              <input v-model="localCustomProvider.baseUrl" class="input w-full text-sm" placeholder="https://api.example.com/v1" />
            </div>
            <div>
              <label class="block text-sm font-medium text-slate-700 mb-1">API Key</label>
              <div class="relative">
                <input v-model="localCustomProvider.apiKey" :type="showApiKeys['custom'] ? 'text' : 'password'" class="input w-full text-sm pr-10" placeholder="输入API Key" />
                <button type="button" @click="$emit('toggle-key', 'custom')" class="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600">
                  {{ showApiKeys['custom'] ? '👁️' : '🙈' }}
                </button>
              </div>
            </div>
            <div>
              <label class="block text-sm font-medium text-slate-700 mb-1">模型名称</label>
              <input v-model="localCustomProvider.model" class="input w-full text-sm" placeholder="gpt-3.5-turbo (可选)" />
            </div>
          </div>
          <div class="flex items-center justify-between">
            <div class="flex items-center space-x-3">
              <button
                @click="$emit('save-custom', localCustomProvider)"
                class="btn-primary text-sm"
                :disabled="!localCustomProvider.name || !localCustomProvider.baseUrl || !localCustomProvider.apiKey"
              >
                💾 保存自定义提供商
              </button>
              <button
                @click="$emit('test-custom', localCustomProvider)"
                class="btn-outline text-sm"
                :disabled="localCustomProvider.testing || !localCustomProvider.name || !localCustomProvider.baseUrl || !localCustomProvider.apiKey"
              >
                {{ localCustomProvider.testing ? '测试中...' : '🧪 测试连接' }}
              </button>
            </div>
            <div v-if="localCustomProvider.testResult" class="text-sm" :class="localCustomProvider.testResult.success ? 'text-green-600' : 'text-red-600'">
              {{ localCustomProvider.testResult.message }}
            </div>
          </div>
        </div>
      </div>

      <div class="flex justify-end space-x-3">
        <button @click="$emit('close')" class="btn-outline">关闭</button>
        <button @click="$emit('save-all')" class="btn-primary">💾 保存所有配置</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { useHelpers } from '../composables/useHelpers.js'

const props = defineProps({
  availableProviders: { type: Array, default: () => [] },
  apiKeys: { type: Object, default: () => ({}) },
  showApiKeys: { type: Object, default: () => ({}) },
  providerModels: { type: Object, default: () => ({}) },
  customModels: { type: Object, default: () => ({}) },
  customProvider: { type: Object, default: () => ({ name: '', baseUrl: '', apiKey: '', model: '', testing: false, testResult: null }) }
})

const emit = defineEmits(['close', 'save-key', 'test-provider', 'toggle-key', 'save-custom', 'test-custom', 'save-all', 'update:apiKeys', 'update:providerModels', 'update:customModels'])

const { getModelOptions, getProviderStatusClass, getProviderStatusText } = useHelpers()

const localCustomProvider = ref({ ...props.customProvider })

const apiProviders = computed(() => props.availableProviders.filter(p => p.type === 'api'))
const cliProviders = computed(() => props.availableProviders.filter(p => p.type === 'cli'))

function handleModelChange(providerKey, value) {
  // Update providerModels
  const newModels = { ...props.providerModels, [providerKey]: value }
  emit('update:providerModels', newModels)

  // Clear custom model value when switching away from custom
  if (value !== 'custom') {
    const newCustomModels = { ...props.customModels }
    delete newCustomModels[providerKey]
    emit('update:customModels', newCustomModels)
  }
}
</script>
