<script setup>
import { computed, onBeforeUnmount, reactive, ref } from 'vue'

const {
  AppAlert, AppBadge, AppButton, AppCard, AppInput, AppSelect, AppStat,
  AppText, onPanelMessage, sendPanelMessage, usePluginI18n,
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

let rowId = 0
const form = reactive({ measurement: '', timestamp: '', fields: [], tags: [] })
const health = ref(false)
const written = ref()
const types = computed(() => ['number', 'integer', 'boolean', 'text'].map(value => ({ value, label: t(value) })))

function add(rows, type = 'text') {
  rows.push({ id: ++rowId, key: '', value: '', type })
}
add(form.fields, 'number')

function valueOf(row) {
  if (row.type === 'text') return row.value
  if (row.type === 'boolean' && ['true', 'false'].includes(row.value.trim().toLowerCase())) {
    return row.value.trim().toLowerCase() === 'true'
  }
  const value = Number(row.value)
  if (row.value.trim() && row.type === 'number' && Number.isFinite(value)) return value
  if (row.value.trim() && row.type === 'integer' && Number.isSafeInteger(value)) return value
  throw new TypeError()
}

function pairs(rows) {
  const entries = rows.map(row => [row.key.trim(), valueOf(row)])
  if (entries.some(([key]) => !key) || new Set(entries.map(([key]) => key)).size !== entries.length) {
    throw new TypeError()
  }
  return Object.fromEntries(entries)
}

async function checkHealth() {
  health.value = Boolean((await run('check_health'))?.ok)
}

async function writePoint() {
  let fields, tags
  written.value = undefined
  try {
    // Decimal fields are sent separately so integral decimal values keep their InfluxDB field type.
    fields = pairs(form.fields)
    tags = pairs(form.tags)
  } catch {
    error.value = t('invalidRows')
    return
  }
  written.value = await run('write_point', {
    measurement: form.measurement.trim(), timestamp: form.timestamp.trim(), fields, tags,
    decimal_fields: form.fields.filter(row => row.type === 'number').map(row => row.key.trim()),
  })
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
    <AppCard>
      <div class="integration-stack">
        <div class="integration-grid">
          <AppStat :label="t('url')" :value="options?.url || '—'" />
          <AppStat :label="t('organization')" :value="options?.organization || '—'" />
          <AppStat :label="t('bucket')" :value="options?.bucket || '—'" />
        </div>
        <div class="integration-actions">
          <AppButton :disabled="disabled" @click="checkHealth">{{ t('checkHealth') }}</AppButton>
          <output v-if="health">{{ t('passing') }}</output>
        </div>
      </div>
    </AppCard>
    <AppCard :title="t('writePoint')">
      <fieldset :disabled="disabled">
        <div class="integration-grid">
          <AppInput v-model="form.measurement" :label="t('measurement')" placeholder="greenhouse" />
          <AppInput v-model="form.timestamp" :label="t('timestamp')" placeholder="2026-01-15T12:00:00Z" />
        </div>
        <AppText variant="muted">{{ t('timestampHelp') }}</AppText>
        <div v-for="group in [{ key: 'fields', label: 'addField' }, { key: 'tags', label: 'addTag' }]"
          :key="group.key" class="integration-stack">
          <AppText as="h3">{{ t(group.key) }}</AppText>
          <div v-for="(row, index) in form[group.key]" :key="row.id" class="integration-grid">
            <AppInput v-model="row.key" :label="`${t('name')} ${index + 1}`" />
            <AppSelect v-if="group.key === 'fields'" v-model="row.type" :label="t('type')" :options="types" :disabled="disabled" />
            <AppInput v-model="row.value" :label="`${t('value')} ${index + 1}`" />
            <div class="integration-actions">
              <AppButton @click="form[group.key].splice(index, 1)">{{ t('remove') }}</AppButton>
            </div>
          </div>
          <div class="integration-actions">
            <AppButton @click="add(form[group.key], group.key === 'fields' ? 'number' : 'text')">{{ t(group.label) }}</AppButton>
          </div>
        </div>
        <div class="integration-actions">
          <AppButton variant="primary" :disabled="!form.measurement.trim() || !form.fields.length"
            @click="writePoint">{{ t('writePoint') }}</AppButton>
          <output v-if="written?.written">{{ t('written') }} · {{ written.measurement }}</output>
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
