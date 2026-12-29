<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'

const {
  AppAlert, AppBadge, AppButton, AppCard, AppEmptyState, AppInput, AppSelect, AppStat,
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

const range = ref('')
const mode = ref('RAW')
const reading = ref()
const appended = ref()
const cells = ref([])
let cellId = 0
const types = computed(() => ['text', 'number', 'boolean'].map(value => ({ value, label: t(value) })))
const modes = computed(() => [{ value: 'RAW', label: t('raw') }, { value: 'USER_ENTERED', label: t('userEntered') }])
const preview = computed(() => (reading.value?.rows || []).slice(0, 100).map(row => row.slice(0, 30)))
const width = computed(() => Math.max(0, ...preview.value.map(row => row.length)))

function addCell() {
  cells.value.push({ id: ++cellId, type: 'text', value: '' })
}
addCell()

async function readRows() {
  const result = await run('read_rows', { range: range.value.trim() })
  if (result) reading.value = result
}

function cellValue(cell) {
  if (cell.type === 'text') return cell.value
  const input = cell.value.trim().toLowerCase()
  if (cell.type === 'boolean' && ['true', 'false'].includes(input)) return input === 'true'
  if (cell.type === 'number' && input && Number.isFinite(Number(input))) return Number(input)
  throw new TypeError()
}

async function appendRow() {
  appended.value = undefined
  let values
  try {
    values = cells.value.map(cellValue)
  } catch {
    error.value = t('invalidCells')
    return
  }
  appended.value = await run('append_row', { range: range.value.trim(), input_mode: mode.value, values })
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
      <fieldset :disabled="disabled">
        <AppStat :label="t('spreadsheet')" :value="options?.spreadsheet_id || '—'" />
        <AppInput v-model="range" :label="t('range')" placeholder="Readings!A1:C100" />
        <div class="integration-actions">
          <AppButton :disabled="!range.trim()" @click="readRows">{{ t('readRows') }}</AppButton>
        </div>
      </fieldset>
    </AppCard>
    <AppCard v-if="reading" :title="reading.range">
      <div class="integration-stack" aria-live="polite">
        <AppStat :label="t('rowCount')" :value="reading.row_count" />
        <AppEmptyState v-if="!preview.length" :description="t('noRows')" />
        <template v-else>
          <AppText v-if="reading.row_count > 100 || reading.rows.some(row => row.length > 30)" variant="muted">{{ t('previewLimit') }}</AppText>
          <div class="sheet-table" tabindex="0" role="region" :aria-label="t('rows')">
            <table :aria-label="reading.range">
              <thead><tr><th v-for="column in width" :key="column" scope="col">{{ column }}</th></tr></thead>
              <tbody>
                <tr v-for="(row, index) in preview" :key="index">
                  <td v-for="column in width" :key="column">{{ row[column - 1] ?? '' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </div>
    </AppCard>
    <AppCard :title="t('appendRow')">
      <fieldset :disabled="disabled">
        <div v-for="(cell, index) in cells" :key="cell.id" class="integration-grid">
          <AppInput v-model="cell.value" :label="`${t('cell')} ${index + 1}`" />
          <AppSelect v-model="cell.type" :label="t('type')" :options="types" :disabled="disabled" />
          <div class="integration-actions">
            <AppButton :disabled="cells.length === 1" @click="cells.splice(index, 1)">{{ t('remove') }}</AppButton>
          </div>
        </div>
        <div class="integration-actions"><AppButton @click="addCell">{{ t('addCell') }}</AppButton></div>
        <AppSelect v-model="mode" :label="t('inputMode')" :options="modes" :disabled="disabled" />
        <div class="integration-actions">
          <AppButton variant="primary" :disabled="!range.trim()" @click="appendRow">{{ t('appendRow') }}</AppButton>
          <output v-if="appended">{{ t('appended') }} · {{ appended.range }}</output>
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

<style>
.sheet-table { max-height: 25rem; overflow: auto; }
.sheet-table table { width: 100%; border-collapse: collapse; text-align: start; }
.sheet-table :is(td, th) { padding: .5rem; border: 1px solid currentColor; text-align: start; min-width: 6rem; }
.sheet-table td { max-width: 20rem; overflow-wrap: anywhere; white-space: pre-wrap; }
</style>
