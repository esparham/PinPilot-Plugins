<script setup>
import { computed, ref, watch } from 'vue'
const { AppAlert, AppBadge, AppButton, AppCard, AppEmptyState, AppStat, AppText, AppToast, useSourcePanel } = window.PinPilotUI
const panel = useSourcePanel()
const { t } = panel

const checkedAt = ref()
watch(() => panel.ports, ports => {
  if (typeof ports.online === 'boolean') checkedAt.value = new Date()
})
const target = computed(() => {
  const host = panel.options.host || '—'
  return panel.options.method === 'tcp' ? (host.includes(':') ? '[' + host + ']' : host) + ':' + (panel.options.port ?? 443) : host
})
const latency = computed(() => typeof panel.ports.latency_ms === 'number'
  ? new Intl.NumberFormat(panel.locale, { maximumFractionDigits: 2 }).format(panel.ports.latency_ms) + ' ms' : '—')
async function check() {
  const result = await panel.run('check')
  if (result) panel.ports = result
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
        <AppStat :label="t('target')" :value="target" />
        <AppButton variant="primary" :disabled="panel.disabled" @click="check">{{ t('check') }}</AppButton>
      </div>
      <div class="source-split">
        <div class="connection-reading" :data-online="panel.ports.online">
          <span class="connection-dot" aria-hidden="true"></span>
          <div class="source-stack">
            <AppText variant="muted">{{ t('method') }} · {{ t(panel.options.method === 'tcp' ? 'tcp' : 'icmp') }}</AppText>
            <strong aria-live="polite">{{ t(panel.ports.online === true ? 'online' : panel.ports.online === false ? 'offline' : 'waiting') }}</strong>
          </div>
        </div>
        <div class="connection-reading source-stack">
          <AppText variant="muted">{{ t('latency') }}</AppText>
          <strong class="source-number">{{ latency }}</strong>
          <AppText v-if="panel.ports.online === false" variant="muted">{{ t('noLatency') }}</AppText>
        </div>
      </div>
      <div class="source-grid">
        <AppStat :label="t('timeout')" :value="(panel.options.timeout_seconds ?? 2) + ' s'" />
        <AppStat :label="t('lastCheck')" :value="checkedAt ? checkedAt.toLocaleTimeString(panel.locale) : '—'" />
      </div>
    </AppCard>
  </main>
</template>
<style>
.connection-reading { display: flex; align-items: center; gap: .9rem; min-height: 8rem; padding: 1rem; border: 1px solid var(--pp-line); border-radius: .7rem; background: var(--pp-input); min-width: 0; }
.connection-reading.source-stack { display: grid; align-content: center; gap: .3rem; }
.connection-reading strong { font-size: clamp(1.5rem, 4vw, 2.5rem); font-weight: 650; overflow-wrap: anywhere; }
.connection-dot { width: 1.1rem; height: 1.1rem; border-radius: 50%; flex: 0 0 1.1rem; background: var(--pp-mutedText); }
[data-online="true"] .connection-dot { background: var(--pp-accent); }
[data-online="false"] .connection-dot { background: #e76775; }
</style>
