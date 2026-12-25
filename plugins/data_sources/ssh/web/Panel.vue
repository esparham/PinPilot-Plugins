<script setup>
import { computed, ref, watch } from 'vue'
const { AppAlert, AppBadge, AppButton, AppCard, AppEmptyState, AppStat, AppText, AppToast, useSourcePanel, AppTextarea, AppTabs } = window.PinPilotUI
const panel = useSourcePanel()
const { t } = panel

const command = ref('')
const manualResult = ref()
const view = ref('stdout')
watch(() => panel.ports, ports => {
  if (ports.exit_code != null) manualResult.value = ports
})
const output = computed(() => manualResult.value)
const target = computed(() => (panel.options.username || '—') + '@' + (panel.options.host || '—') + ':' + (panel.options.port ?? 22))
const tabs = computed(() => ['stdout', 'stderr'].map(value => ({ value, label: t(value) })))
async function run(action) {
  const result = await panel.run(action, action === 'execute' ? { command: command.value } : {})
  if (result) {
    manualResult.value = result
    view.value = result.ok === false && result.stderr ? 'stderr' : 'stdout'
  }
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
        <AppStat :label="t('target')" :value="target" :detail="panel.options.identity_file || t('defaultIdentity')" />
        <AppButton :disabled="panel.disabled" @click="run('test_connection')">{{ t('test') }}</AppButton>
      </div>
      <AppStat :label="t('timeout')" :value="(panel.options.timeout_seconds ?? 10) + ' s'" />
    </AppCard>
    <AppCard :title="t('console')">
      <fieldset :disabled="panel.disabled">
        <div class="terminal-command">
          <AppTextarea v-model="command" :label="t('command')" rows="5" spellcheck="false" placeholder="uname -a" />
        </div>
        <div class="source-actions">
          <AppButton variant="primary" :disabled="panel.disabled || !command.trim()" @click="run('execute')">{{ t('execute') }}</AppButton>
        </div>
      </fieldset>
    </AppCard>
    <AppCard>
      <AppEmptyState v-if="!output" :description="t('noExecution')" />
      <template v-else>
        <div class="source-actions">
          <AppStat :label="t('exitCode')" :value="output.exit_code" />
          <AppBadge :tone="output.ok ? 'accent' : 'danger'" :label="t(output.ok ? 'succeeded' : 'failed')" />
        </div>
        <AppTabs v-model="view" :label="t('console')" :tabs="tabs">
          <template #stdout><pre class="source-output ssh-terminal" tabindex="0">{{ output.stdout || t('noOutput') }}</pre></template>
          <template #stderr><pre class="source-output ssh-terminal" tabindex="0">{{ output.stderr || t('noOutput') }}</pre></template>
        </AppTabs>
      </template>
    </AppCard>
  </main>
</template>
<style>
.terminal-command textarea { font-family: ui-monospace, monospace; }
.ssh-terminal { min-height: 10rem; }
</style>
