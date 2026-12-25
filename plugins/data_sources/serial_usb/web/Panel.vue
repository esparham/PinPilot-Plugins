<script setup>
import { computed, ref, watch } from 'vue'
const { AppAlert, AppBadge, AppButton, AppCard, AppEmptyState, AppStat, AppText, AppToast, useSourcePanel, AppInput, AppSelect, AppTextarea, AppTabs } = window.PinPilotUI
const panel = useSourcePanel()
const { t } = panel

const data = ref('')
const encoding = ref('text')
const ending = ref('none')
const maxBytes = ref(256)
const discovered = ref()
const readResult = ref()
const written = ref()
const view = ref('text')
const formats = computed(() => [{ value: 'text', label: t('utf8') }, { value: 'hex', label: t('hex') }])
const endings = computed(() => [{ value: 'none', label: t('none') }, ...['LF', 'CRLF', 'CR'].map(label => ({ value: label.toLowerCase(), label }))])
const serialConfig = computed(() => [panel.options.baud_rate ?? 115200, (panel.options.data_bits ?? 8) + (panel.options.parity ?? 'N') + (panel.options.stop_bits ?? 1), panel.options.flow_control && panel.options.flow_control !== 'none' ? panel.options.flow_control.toUpperCase() : ''].filter(Boolean).join(' · '))
const readCount = computed(() => Number.isInteger(Number(maxBytes.value)) && Number(maxBytes.value) > 0 && Number(maxBytes.value) <= 65536)
const canWrite = computed(() => data.value.length > 0)
watch(() => panel.ports, ports => {
  if (ports.bytes_read != null) readResult.value = ports
  if (ports.written != null) written.value = ports.written
})
const received = computed(() => readResult.value)
async function discover() {
  const result = await panel.run('list_ports')
  if (result) discovered.value = result.ports
}
async function invoke(action) {
  const parameters = {}
  if (action !== 'read') {
    if (!canWrite.value) return
    if (encoding.value === 'hex' && !/^(?:[0-9a-f]{2}\s*)+$/i.test(data.value.trim())) {
      panel.error = t('invalidHex')
      return
    }
    Object.assign(parameters, { data: data.value, encoding: encoding.value, line_ending: ending.value })
  }
  if (action !== 'write') {
    if (!readCount.value) return
    parameters.max_bytes = Number(maxBytes.value)
  }
  const result = await panel.run(action, parameters)
  if (result) {
    panel.ports = { ...panel.ports, connected: true, ...result }
    if (action === 'write') written.value = result.written
    else readResult.value = result
  }
}
async function disconnect() {
  const result = await panel.run('disconnect')
  if (result) panel.ports = { ...panel.ports, ...result }
}
</script>

<template>
  <main class="source-workspace" :aria-busy="panel.busy">
    <header class="source-header">
      <div>
        <AppText as="h1" variant="heading">{{ t('title') }}</AppText>
        <AppText variant="muted">{{ t('subtitle') }}</AppText>
      </div>
      <AppBadge :tone="!panel.available ? 'danger' : 'neutral'" :label="t(!panel.ready || panel.busy ? 'working' : panel.available ? 'ready' : 'unavailable')" />
    </header>
    <AppAlert v-if="panel.error || panel.sourceError" :key="panel.error || panel.sourceError" urgent :message="panel.error || panel.sourceError" :dismiss-label="t('dismiss')" @dismiss="panel.dismissError()" />
    <AppAlert v-else-if="!panel.available" urgent :message="t('offlineNotice')" />
    <AppToast v-if="panel.completed && !panel.error && !panel.sourceError" :message="t('success')" :duration="3500" @dismiss="panel.completed = false" />
    <AppCard>
      <div class="source-actions">
        <AppStat :label="t('port')" :value="panel.options.port || '—'" :detail="serialConfig" />
        <div class="source-actions">
          <AppBadge :tone="panel.ports.connected === true ? 'accent' : 'neutral'" :label="t(panel.ports.connected === true ? 'connected' : panel.ports.connected === false ? 'disconnected' : 'unknown')" />
          <AppButton :disabled="panel.disabled" @click="disconnect">{{ t('disconnect') }}</AppButton>
        </div>
      </div>
    </AppCard>
    <div class="source-split">
      <AppCard :title="t('console')">
        <fieldset :disabled="panel.disabled">
          <div class="source-grid">
            <div class="source-field"><span class="field-label">{{ t('format') }}</span><AppSelect v-model="encoding" :label="t('format')" :options="formats" :disabled="panel.disabled" /></div>
            <div v-if="encoding === 'text'" class="source-field"><span class="field-label">{{ t('ending') }}</span><AppSelect v-model="ending" :label="t('ending')" :options="endings" :disabled="panel.disabled" /></div>
          </div>
          <div><AppTextarea v-model="data" :label="t('data')" rows="5" spellcheck="false" :maxlength="131072" /></div>
          <div><AppInput v-model.number="maxBytes" type="number" :label="t('maxBytes')" min="1" max="65536" step="1" /></div>
          <div class="source-actions">
            <AppButton :disabled="panel.disabled || !readCount" @click="invoke('read')">{{ t('read') }}</AppButton>
            <AppButton :disabled="panel.disabled || !canWrite" @click="invoke('write')">{{ t('write') }}</AppButton>
            <AppButton variant="primary" :disabled="panel.disabled || !readCount || !canWrite" @click="invoke('exchange')">{{ t('exchange') }}</AppButton>
          </div>
        </fieldset>
      </AppCard>
      <AppCard :title="t('response')">
        <div class="source-grid">
          <AppStat :label="t('bytesRead')" :value="received?.bytes_read ?? '—'" />
          <AppStat :label="t('bytesWritten')" :value="written ?? panel.ports.written ?? '—'" />
        </div>
        <AppEmptyState v-if="!received" :description="t('notRead')" />
        <AppTabs v-else v-model="view" :label="t('response')" :tabs="formats">
          <template #text><pre class="source-output" tabindex="0">{{ received.text || t('noData') }}</pre></template>
          <template #hex><pre class="source-output" tabindex="0">{{ received.hex || t('noData') }}</pre></template>
        </AppTabs>
      </AppCard>
    </div>
    <AppCard :title="t('ports')" :description="t('discoverHint')">
      <div class="source-actions"><AppButton :disabled="panel.disabled" @click="discover">{{ t('discover') }}</AppButton></div>
      <AppEmptyState v-if="discovered && !discovered.length" :description="t('noPorts')" />
      <ul v-else-if="discovered" class="source-list">
        <li v-for="item in discovered" :key="item.port"><strong>{{ item.port }}</strong><AppText variant="muted">{{ item.description }}</AppText></li>
      </ul>
    </AppCard>
  </main>
</template>
