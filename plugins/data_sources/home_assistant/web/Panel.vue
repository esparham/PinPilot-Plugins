<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'

const {
  AppAlert, AppBadge, AppButton, AppCard, AppInput, AppSelect, AppStat,
  AppText, AppTextarea, onPanelMessage, sendPanelMessage, usePluginI18n,
} = window.PinPilotUI

const { t } = usePluginI18n()
const options = ref()
const available = ref(true)
const sourceError = ref('')
const error = ref('')
const busy = ref(false)
const disabled = computed(() => !options.value || !available.value || busy.value)
let sequence = 0
let pending

const stop = onPanelMessage(message => {
  if (message.type === 'init') options.value = message.options || {}
  if (message.type === 'state') {
    available.value = message.state?.available !== false
    sourceError.value = message.state?.error || ''
  }
  if (!pending || message.id !== pending.id) return
  if (message.type !== 'actionResult' && message.type !== 'error') return
  const request = pending
  pending = undefined
  clearTimeout(request.timer)
  if (message.type === 'error') request.reject(new Error(message.message || t('failed')))
  else request.resolve(message.result)
})

async function run(action, parameters = {}) {
  if (disabled.value) return
  error.value = ''
  busy.value = true
  try {
    return await new Promise((resolve, reject) => {
      const id = ++sequence
      const timer = setTimeout(() => {
        pending = undefined
        reject(new Error(t('timedOut')))
      }, 20_000)
      pending = { id, timer, resolve, reject }
      sendPanelMessage('action', { id, action, parameters })
    })
  } catch (failure) {
    error.value = failure.message
  } finally {
    busy.value = false
  }
}

onBeforeUnmount(() => {
  stop()
  if (!pending) return
  clearTimeout(pending.timer)
  pending.reject(new Error(t('failed')))
  pending = undefined
})

const entities = ref([])
const loaded = ref(false)
const filter = ref('')
const entity = ref('')
const service = ref('')
const serviceData = ref('')
const reading = ref()
const called = ref()
const choices = computed(() => {
  const match = filter.value.trim().toLowerCase()
  return entities.value.filter(item => `${item.name} ${item.entity_id}`.toLowerCase().includes(match))
    .slice(0, 100).map(item => ({ value: item.entity_id, label: `${item.name} · ${item.entity_id} · ${item.state}` }))
})

async function loadEntities() {
  const result = await run('list_entities')
  if (!result) return
  entities.value = result.entities
  loaded.value = true
}

async function readEntity() {
  const result = await run('read_entity', { entity_id: entity.value.trim() })
  if (result) reading.value = result
}

async function callService() {
  let data
  called.value = undefined
  try {
    data = serviceData.value.trim() ? JSON.parse(serviceData.value) : {}
    if (!data || typeof data !== 'object' || Array.isArray(data)) throw new TypeError()
  } catch {
    error.value = t('invalidData')
    return
  }
  called.value = await run('call_service', { service: service.value.trim(), entity_id: entity.value.trim(), data })
}
</script>
<template>
  <main class="integration" :aria-busy="busy">
    <header class="integration-header">
      <div>
        <AppText as="h1" variant="heading">{{ t('title') }}</AppText>
        <AppText variant="muted">{{ t('description') }}</AppText>
      </div>
      <AppBadge :label="t(!options ? 'waiting' : !available ? 'unavailable' : busy ? 'working' : 'ready')" />
    </header>
    <AppAlert v-if="error || sourceError" :message="error || sourceError" :dismiss-label="t('dismiss')"
      urgent @dismiss="error = ''; sourceError = ''" />
    <AppCard :title="t('entities')">
      <fieldset :disabled="disabled">
        <AppStat :label="t('url')" :value="options?.url || '—'" />
        <div class="integration-actions">
          <AppButton @click="loadEntities">{{ t('loadEntities') }}</AppButton>
        </div>
        <div v-if="entities.length" class="integration-grid">
          <AppInput v-model="filter" :label="t('search')" />
          <AppSelect :model-value="entity" :label="t('choose')" :options="choices" :disabled="disabled || !choices.length"
            @update:model-value="entity = $event" />
        </div>
        <AppText v-if="loaded && !choices.length" variant="muted">{{ t('noMatches') }}</AppText>
        <AppText v-else-if="!loaded" variant="muted">{{ t('noEntities') }}</AppText>
        <AppInput v-model="entity" :label="t('entityId')" placeholder="sensor.temperature" />
        <div class="integration-actions">
          <AppButton variant="primary" :disabled="!entity.trim()" @click="readEntity">{{ t('readEntity') }}</AppButton>
        </div>
      </fieldset>
    </AppCard>
    <AppCard v-if="reading" :title="reading.entity_id">
      <div class="integration-stack" aria-live="polite">
        <div class="integration-grid">
          <AppStat :label="t('state')" :value="reading.state" />
          <AppStat :label="t('updated')" :value="reading.last_updated || '—'" />
        </div>
        <AppText as="h3">{{ t('attributes') }}</AppText>
        <pre tabindex="0">{{ JSON.stringify(reading.attributes, null, 2) }}</pre>
      </div>
    </AppCard>
    <AppCard :title="t('callService')">
      <fieldset :disabled="disabled">
        <AppInput v-model="service" :label="t('service')" placeholder="light.turn_on" />
        <AppTextarea v-model="serviceData" :label="t('serviceData')" rows="3" placeholder="{}" />
        <div class="integration-actions">
          <AppButton :disabled="!service.trim()" @click="callService">{{ t('callService') }}</AppButton>
        </div>
        <div v-if="called?.ok" class="integration-stack" role="status">
          <AppText>{{ t('serviceDone') }}</AppText>
          <AppStat :label="t('changed')" :value="called.changed_entities.join(', ') || '—'" />
        </div>
      </fieldset>
    </AppCard>
  </main>
</template>

<style>
.integration { display: grid; align-content: start; gap: 1rem; padding: 1rem; max-width: 76rem; margin-inline: auto; }
.integration-header, .integration-actions { display: flex; flex-wrap: wrap; align-items: center; gap: .75rem; }
.integration-header { justify-content: space-between; }
.integration :is(h1, h2, p) { margin: 0; overflow-wrap: anywhere; }
.integration-header > div, .integration-stack { display: grid; gap: .75rem; min-width: 0; }
.integration :is(.app-card, .app-stat, fieldset) { min-width: 0; }
.integration fieldset { display: grid; gap: .75rem; margin: 0; padding: 0; border: 0; }
.integration-grid { display: grid; gap: .75rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 12rem), 1fr)); }
.integration :is(pre, dd, output) { overflow-wrap: anywhere; }
.integration pre { margin: 0; white-space: pre-wrap; overflow: auto; max-height: 22rem; }
.integration fieldset:disabled { opacity: .8; }
@media (max-width: 30rem) { .integration { padding: .65rem; } }
</style>
