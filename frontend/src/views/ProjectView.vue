<template>
  <div class="flex-1 flex flex-col lg:flex-row gap-4 lg:gap-6 min-h-0">
    <ProjectSidebar
      :currentProject="currentProject"
      :currentPhase="currentPhase"
      :units="units"
      :documents="documents"
      :providers="providers"
      :tokenStats="tokenStats"
      :selectedUnit="selectedUnit"
      :activeTab="activeTab"
      @select-unit="handleSelectUnit"
      @select-doc="selectedDoc = $event"
      @switch-tab="activeTab = $event"
      @start="$emit('start')"
      @resume="$emit('resume')"
      @pause="$emit('pause')"
      @restart="$emit('restart')"
      @restart-phase="$emit('restart-phase')"
      @submit-feedback="$emit('submit-feedback', $event)"
      @skip-feedback="$emit('skip-feedback')"
      @refresh-tokens="$emit('refresh-tokens')"
      @optimize="$emit('optimize', $event)"
      @complete="$emit('complete')"
      @global-optimize="$emit('global-optimize')"
      @restart-unit="$emit('restart-unit', $event)"
      @continue-unit="$emit('continue-unit', $event)"
    />

    <DiscussionPanel
      :currentProject="currentProject"
      :selectedUnit="selectedUnit"
      :selectedDoc="selectedDoc"
      :messages="messages"
      :unitMessages="unitMessages"
      :userMessages="userMessages"
      :allMessages="allMessages"
      :isAgentThinking="isAgentThinking"
      :thinkingRole="thinkingRole"
      :currentPhase="currentPhase"
      :interventionRequired="interventionRequired"
      :wsConnected="wsConnected"
      :usePolling="usePolling"
      :aiCallFailed="aiCallFailed"
      @send-message="$emit('send-message', $event)"
      @interrupt="$emit('interrupt')"
      @resolve="$emit('resolve', $event)"
      @retry-ai="$emit('retry-ai')"
      @skip-ai="$emit('skip-ai')"
      @optimize-doc="$emit('optimize-doc', $event)"
      @close-doc="selectedDoc = null"
    />
  </div>
</template>

<script setup>
import { ref } from 'vue'
import ProjectSidebar from '../components/ProjectSidebar.vue'
import DiscussionPanel from '../components/DiscussionPanel.vue'

const props = defineProps({
  currentProject: { type: Object, default: null },
  currentPhase: { type: String, default: '' },
  units: { type: Array, default: () => [] },
  documents: { type: Array, default: () => [] },
  providers: { type: Array, default: () => [] },
  tokenStats: { type: Array, default: () => [] },
  messages: { type: Array, default: () => [] },
  unitMessages: { type: Array, default: () => [] },
  userMessages: { type: Array, default: () => [] },
  allMessages: { type: Array, default: () => [] },
  isAgentThinking: { type: Boolean, default: false },
  thinkingRole: { type: String, default: '' },
  interventionRequired: { type: Boolean, default: false },
  wsConnected: { type: Boolean, default: false },
  usePolling: { type: Boolean, default: false },
  aiCallFailed: { type: Object, default: null },
  selectedUnit: { type: Object, default: null }
})

const emit = defineEmits(['start', 'resume', 'pause', 'restart', 'restart-phase', 'submit-feedback', 'skip-feedback', 'refresh-tokens', 'send-message', 'interrupt', 'resolve', 'select-unit', 'optimize', 'complete', 'retry-ai', 'skip-ai', 'optimize-doc', 'global-optimize', 'restart-unit', 'continue-unit'])

const selectedDoc = ref(null)
const activeTab = ref('units')

function handleSelectUnit(unit) {
  selectedDoc.value = null
  emit('select-unit', unit)
}
</script>
