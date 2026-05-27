<template>
  <div class="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
    <div class="bg-white rounded-2xl p-8 w-full max-w-lg shadow-xl border border-slate-250">
      <h2 class="text-2xl font-bold text-teal-900 mb-6">➕ 创建新项目</h2>
      <div class="space-y-4">
        <div>
          <label class="block text-sm font-medium text-teal-700 mb-2">项目名称</label>
          <input v-model="newProject.name" class="input" placeholder="例：电商后台系统" />
        </div>
        <div>
          <label class="block text-sm font-medium text-teal-700 mb-2">需求描述</label>
          <textarea v-model="newProject.context" class="input h-32" placeholder="描述您的项目需求..."></textarea>
        </div>
        <div>
          <label class="block text-sm font-medium text-teal-700 mb-2">AI配置</label>
          <div class="space-y-3">
            <!-- Leader选择 -->
            <div class="flex items-center justify-between p-3 bg-teal-50 rounded-lg">
              <div>
                <p class="text-sm font-medium text-teal-700">项目管理者</p>
                <p class="text-xs text-orange-500">负责项目整体推进</p>
              </div>
              <div class="flex items-center space-x-2">
                <select v-model="newProject.leader" class="input w-40">
                  <option value="">请选择Leader</option>
                  <optgroup label="已配置的AI提供商">
                    <option v-for="provider in availableConfiguredProviders" :key="provider.id" :value="provider.id">
                      {{ provider.name }} ({{ provider.provider_name }})
                    </option>
                  </optgroup>
                  <optgroup label="CLI提供商">
                    <option v-for="provider in availableProviders.filter(p => p.type === 'cli' && p.available)" :key="provider.name" :value="provider.name.toLowerCase().replace(' ', '-')">
                      {{ provider.name }} (CLI)
                    </option>
                  </optgroup>
                </select>
                <button class="text-green-500 hover:text-green-600">√</button>
              </div>
            </div>

            <!-- 讨论者列表 -->
            <div v-for="(discusser, index) in newProject.discussers" :key="index" class="flex items-center justify-between p-3 bg-teal-50 rounded-lg">
              <div>
                <p class="text-sm font-medium text-teal-700">讨论者 {{ index + 1 }}</p>
              </div>
              <div class="flex items-center space-x-2">
                <select v-model="discusser.provider" class="input w-40">
                  <option value="">请选择讨论者</option>
                  <optgroup label="已配置的AI提供商">
                    <option v-for="provider in availableConfiguredProviders" :key="provider.id" :value="provider.id">
                      {{ provider.name }} ({{ provider.provider_name }})
                    </option>
                  </optgroup>
                  <optgroup label="CLI提供商">
                    <option v-for="provider in availableProviders.filter(p => p.type === 'cli' && p.available)" :key="provider.name" :value="provider.name.toLowerCase().replace(' ', '-')">
                      {{ provider.name }} (CLI)
                    </option>
                  </optgroup>
                </select>
                <button @click="removeDiscusser(index)" class="text-red-500 hover:text-red-600">✕</button>
              </div>
            </div>

            <!-- 讨论者自定义配置（当选择custom时显示） -->
            <div v-for="(discusser, index) in newProject.discussers" :key="'custom-'+index">
              <div v-if="discusser.provider === 'custom'" class="p-3 bg-teal-50 rounded-lg space-y-2">
                <input v-model="discusser.custom.baseUrl" class="input text-sm" placeholder="Base URL" />
                <div class="relative">
                  <input v-model="discusser.custom.apiKey" :type="showApiKeys['discusser-'+index] ? 'text' : 'password'" class="input text-sm pr-10" placeholder="API Key" />
                  <button type="button" @click="toggleKeyVisibility('discusser-'+index)" class="absolute right-2 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600">
                    {{ showApiKeys['discusser-'+index] ? '👁️' : '🙈' }}
                  </button>
                </div>
                <input v-model="discusser.custom.model" class="input text-sm" placeholder="模型名称 (可选)" />
              </div>
            </div>

            <button @click="addDiscusser" class="btn-outline w-full text-sm">
              ➕ 添加讨论者
            </button>
          </div>
        </div>
      </div>
      <div class="flex justify-end space-x-3 mt-6">
        <button @click="$emit('close')" class="btn-outline">取消</button>
        <button @click="handleCreate" class="btn-primary">创建项目</button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'

const props = defineProps({
  availableConfiguredProviders: { type: Array, default: () => [] },
  availableProviders: { type: Array, default: () => [] },
  apiKeys: { type: Object, default: () => ({}) },
  showApiKeys: { type: Object, default: () => ({}) }
})

const emit = defineEmits(['close', 'created'])

const newProject = ref({
  name: '', context: '', leader: '',
  discussers: [{ provider: '' }, { provider: '' }]
})

function addDiscusser() {
  newProject.value.discussers.push({ provider: '' })
}

function removeDiscusser(index) {
  newProject.value.discussers.splice(index, 1)
}

function toggleKeyVisibility(key) {
  props.showApiKeys[key] = !props.showApiKeys[key]
}

function handleCreate() {
  if (!newProject.value.name.trim()) return
  emit('created', {
    name: newProject.value.name,
    context: newProject.value.context,
    leader: newProject.value.leader,
    discussers: newProject.value.discussers
  })
}
</script>
