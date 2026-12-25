<script setup>
import { computed, ref, watch } from 'vue'
const { AppAlert, AppBadge, AppButton, AppCard, AppEmptyState, AppStat, AppText, AppToast, useSourcePanel, AppInput, AppTextarea, AppCheckbox, AppTabs } = window.PinPilotUI
const panel = useSourcePanel()
const { t } = panel

const devices = ref()
const services = ref()
const characteristic = ref('')
const data = ref('')
const response = ref(true)
const reading = ref()
const written = ref()
const view = ref('hex')
const views = computed(() => [{ value: 'hex', label: t('hex') }, { value: 'text', label: t('text') }])
const deviceConfigured = computed(() => !!panel.options.address)
const canAccess = computed(() => deviceConfigured.value && !!characteristic.value.trim())
const foundDevices = computed(() => devices.value ?? panel.ports.devices)
const foundServices = computed(() => services.value ?? panel.ports.services)
watch(() => panel.ports, ports => {
  if (ports.devices) devices.value = ports.devices
  if (ports.services) services.value = ports.services
  if (ports.bytes_read != null) reading.value = ports
  if (ports.written != null) written.value = ports.written
})
const latest = computed(() => reading.value)
async function scan() {
  const result = await panel.run('scan')
  if (result) devices.value = result.devices
}
async function listServices() {
  const result = await panel.run('services')
  if (result) services.value = result.services
}
async function read() {
  const result = await panel.run('read', { characteristic: characteristic.value.trim() })
  if (result) reading.value = result
}
async function write() {
  if (!/^(?:[0-9a-f]{2}\s*)+$/i.test(data.value.trim())) {
    panel.error = t('invalidHex')
    return
  }
  const result = await panel.run('write', { characteristic: characteristic.value.trim(), hex: data.value, response: response.value })
  if (result) written.value = result.written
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
        <AppStat :label="t('address')" :value="panel.options.address || t('notConfigured')" />
        <AppButton variant="primary" :disabled="panel.disabled" @click="scan">{{ t('scan') }}</AppButton>
      </div>
    </AppCard>
    <div class="source-split">
      <AppCard :title="t('devices')" :description="t('scanHint')">
        <AppEmptyState v-if="!foundDevices?.length" :description="t('noDevices')" />
        <ul v-else class="source-list" style="max-height: 28rem; overflow-y: auto" tabindex="0" :aria-label="t('devices')">
          <li v-for="device in foundDevices" :key="device.address">
            <div class="source-actions">
              <strong>{{ device.name || t('unnamed') }}</strong>
              <AppBadge v-if="device.rssi != null" :label="device.rssi + ' dBm'" />
            </div>
            <AppText variant="muted">{{ device.address }}</AppText>
          </li>
        </ul>
      </AppCard>
      <AppCard :title="t('services')">
        <AppButton :disabled="panel.disabled || !deviceConfigured" @click="listServices">{{ t('listServices') }}</AppButton>
        <AppEmptyState v-if="!foundServices?.length" :description="t('noServices')" />
        <ul v-else class="source-list">
          <li v-for="service in foundServices" :key="service.uuid" class="source-stack">
            <strong>{{ service.uuid }}</strong>
            <div v-for="(item, index) in service.characteristics" :key="item.uuid + index" class="source-stack">
              <AppButton style="overflow-wrap:anywhere;white-space:normal" :disabled="panel.disabled" :variant="characteristic === item.uuid ? 'primary' : 'ghost'" @click="characteristic = item.uuid">{{ item.uuid }}</AppButton>
              <AppText variant="muted">{{ item.properties.join(' · ') }}</AppText>
            </div>
          </li>
        </ul>
      </AppCard>
    </div>
    <div class="source-split">
      <AppCard :title="t('characteristic')">
        <fieldset :disabled="panel.disabled">
          <div><AppInput v-model="characteristic" :label="t('characteristic')" spellcheck="false" /></div>
          <AppButton :disabled="panel.disabled || !canAccess" @click="read">{{ t('read') }}</AppButton>
          <div><AppTextarea v-model="data" :label="t('data')" rows="3" spellcheck="false" /></div>
          <label><AppCheckbox v-model="response" /> {{ t('response') }}</label>
          <AppButton variant="primary" :disabled="panel.disabled || !canAccess || !data.trim()" @click="write">{{ t('write') }}</AppButton>
        </fieldset>
      </AppCard>
      <AppCard :title="t('output')">
        <div class="source-grid">
          <AppStat :label="t('bytesRead')" :value="latest?.bytes_read ?? '—'" />
          <AppStat :label="t('bytesWritten')" :value="written ?? panel.ports.written ?? '—'" />
        </div>
        <AppEmptyState v-if="!latest" :description="t('noReading')" />
        <AppTabs v-else v-model="view" :label="t('output')" :tabs="views">
          <template #hex><pre class="source-output" tabindex="0">{{ latest.hex || '—' }}</pre></template>
          <template #text><pre class="source-output" tabindex="0">{{ latest.text || '—' }}</pre></template>
        </AppTabs>
      </AppCard>
    </div>
  </main>
</template>
