<template>
  <header class="bg-teal-900 border-b border-teal-700 sticky top-0 z-50">
    <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
      <div class="flex items-center justify-between h-16">
        <div class="flex items-center space-x-3 cursor-pointer" @click="$emit('go-home')">
          <span class="text-2xl">🦄</span>
          <div>
            <h1 class="text-lg font-bold text-white">獬豸</h1>
            <p class="text-xs text-teal-300">Project Xiezhi</p>
          </div>
        </div>
        <nav class="flex items-center space-x-4">
          <button v-if="currentView !== 'home'" @click="$emit('go-home')" class="btn-outline text-sm">
            🏠 首页
          </button>
          <div class="flex items-center space-x-2">
            <div class="w-2 h-2 rounded-full" :class="wsConnected ? 'bg-green-400' : 'bg-red-400'"></div>
            <span class="text-sm text-teal-300">{{ wsConnected ? '已连接' : '未连接' }}</span>
          </div>
        </nav>
      </div>
    </div>
  </header>
</template>

<script setup>
defineProps({
  currentView: { type: String, default: 'home' },
  wsConnected: { type: Boolean, default: false }
})

defineEmits(['go-home'])
</script>
