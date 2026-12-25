<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'

const { AppAccordion, AppAlert, AppBadge, AppButton, AppCard, AppCheckbox, AppDialog, AppEmptyState, AppInput, AppSelect,
  AppStat, AppTabs, AppText, AppTextarea, AppToast, onPanelMessage, sendPanelMessage, useSourcePanel } = window.PinPilotUI
const panel = useSourcePanel()
const { t } = panel
const tab = ref('compose')
const mode = ref('send_message')
const advanced = ref(false)
const chatId = ref('')
const text = ref('')
const caption = ref('')
const media = ref('')
const parseMode = ref('')
const silent = ref(false)
const replyTo = ref(0)
const keyboard = ref('')
const latitude = ref('')
const longitude = ref('')
const chatAction = ref('typing')
const messageId = ref('')
const editText = ref('')
const callbackId = ref('')
const callbackText = ref('')
const showAlert = ref(false)
const limit = ref(20)
const messages = ref([])
const commands = ref('[]')
const webhookUrl = ref('')
const webhookSecret = ref('')
const webhookCredential = ref('')
onBeforeUnmount(onPanelMessage(message => {
  if (message.type === 'credentialSelection' && message.id === 1 && message.accepted) {
    webhookCredential.value = message.credentialId || ''
  }
}))
const dropUpdates = ref(false)
const confirming = ref('')
const bot = ref()
const lastResult = ref()
const tabs = computed(() => ['compose', 'inbox', 'manage', 'settings'].map(value => ({ value, label: t(value) })))
const modes = computed(() => [
  ['send_message', 'sendText'], ['send_photo', 'sendPhoto'], ['send_document', 'sendDocument'],
  ['send_location', 'sendLocation'], ['send_chat_action', 'sendChatAction'],
].map(([value, key]) => ({ value, label: t(key) })))
const formats = computed(() => [{ value: '', label: t('plain') }, { value: 'HTML', label: 'HTML' }, { value: 'MarkdownV2', label: 'MarkdownV2' }])
const chatActions = computed(() => ['typing', 'upload_photo', 'upload_document', 'record_video', 'record_voice', 'upload_voice', 'find_location'].map(value => ({ value, label: t(value) })))
const hasChat = computed(() => !!(chatId.value.trim() || panel.options.default_chat_id))
const hasMessageId = computed(() => Number.isInteger(Number(messageId.value)) && Number(messageId.value) > 0)
const validLocation = computed(() => latitude.value !== '' && longitude.value !== '' &&
  Number.isFinite(Number(latitude.value)) && Math.abs(Number(latitude.value)) <= 90 &&
  Number.isFinite(Number(longitude.value)) && Math.abs(Number(longitude.value)) <= 180)
const canSend = computed(() => hasChat.value && ({
  send_message: !!text.value.trim() && Number.isInteger(Number(replyTo.value)) && Number(replyTo.value) >= 0,
  send_photo: !!media.value.trim(), send_document: !!media.value.trim(),
  send_location: validLocation.value, send_chat_action: true,
}[mode.value]))
const validLimit = computed(() => Number.isInteger(Number(limit.value)) && Number(limit.value) >= 1 && Number(limit.value) <= 100)
const latest = computed(() => panel.ports.last_message ?? '—')
watch(() => panel.options, options => {
  if (!chatId.value) chatId.value = options.default_chat_id || ''
})
async function run(action, parameters = {}) {
  const result = await panel.run(action, parameters)
  if (result !== undefined) lastResult.value = result
  return result
}
async function identify(action) {
  const result = await run(action)
  if (result) bot.value = result
}
function parseArray(value) {
  try {
    const parsed = JSON.parse(value)
    if (Array.isArray(parsed)) return parsed
  } catch { /* The same local error is shown for invalid JSON and non-array values. */ }
  panel.error = t('invalidJson')
}
async function send() {
  if (!canSend.value) return
  const parameters = { chat_id: chatId.value.trim() }
  if (mode.value === 'send_message') {
    Object.assign(parameters, {
      text: text.value, parse_mode: parseMode.value, reply_to_message_id: Number(replyTo.value),
      disable_notification: silent.value,
    })
    if (keyboard.value.trim()) {
      const parsed = parseArray(keyboard.value)
      if (!parsed) return
      parameters.inline_keyboard = parsed
    }
  } else if (['send_photo', 'send_document'].includes(mode.value)) {
    Object.assign(parameters, {
      [mode.value === 'send_photo' ? 'photo' : 'document']: media.value.trim(),
      caption: caption.value, disable_notification: silent.value,
    })
    if (mode.value === 'send_photo') parameters.parse_mode = parseMode.value
  } else if (mode.value === 'send_location') {
    Object.assign(parameters, { latitude: Number(latitude.value), longitude: Number(longitude.value) })
  } else {
    parameters.action = chatAction.value
  }
  await run(mode.value, parameters)
}
async function poll() {
  const result = await run('poll_updates', { limit: Number(limit.value) })
  if (result) {
    messages.value = result.messages || []
    lastResult.value = { count: result.count }
    const last = messages.value.at(-1)
    if (last) panel.ports = { ...panel.ports, last_message: last.text, last_chat_id: last.chat_id, last_from: last.from_user, new_count: result.count }
  }
}
function useMessage(message) {
  chatId.value = message.chat_id
  messageId.value = message.message_id
  editText.value = message.text
  tab.value = 'manage'
}
async function getCommands() {
  const result = await run('get_my_commands')
  if (result) commands.value = JSON.stringify(result.commands, null, 2)
}
async function setCommands() {
  if (!parseArray(commands.value)) return
  await run('set_my_commands', { commands: commands.value })
}
async function getWebhook() {
  const result = await run('get_webhook_info')
  if (result) webhookUrl.value = result.url || ''
}
async function setWebhook() {
  const secret = webhookCredential.value ? { credential_id: webhookCredential.value } : webhookSecret.value
  const result = await run('set_webhook', { url: webhookUrl.value.trim(), ...(secret ? { secret_token: secret } : {}) })
  if (result) webhookSecret.value = ''
}
async function confirmAction() {
  if (confirming.value === 'delete_message') await run('delete_message', { chat_id: chatId.value.trim(), message_id: Number(messageId.value) })
  else if (confirming.value === 'delete_webhook') await run('delete_webhook', { drop_pending_updates: dropUpdates.value })
  confirming.value = ''
}
const confirmOpen = computed({ get: () => !!confirming.value, set: value => { if (!value) confirming.value = '' } })
function date(value) {
  return value ? new Date(value * 1000).toLocaleString(panel.locale) : ''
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
        <div class="source-stack">
          <strong>{{ bot?.username ? '@' + bot.username : t('botInfo') }}</strong>
          <AppText v-if="bot?.first_name" variant="muted">{{ bot.first_name }}</AppText>
        </div>
        <div class="source-actions">
          <AppBadge v-if="bot?.ok" tone="accent" :label="t('connected')" />
          <AppButton :disabled="panel.disabled" @click="identify('get_me')">{{ t('getBotInfo') }}</AppButton>
          <AppButton :disabled="panel.disabled" @click="identify('test_connection')">{{ t('test') }}</AppButton>
        </div>
      </div>
      <div class="source-grid">
        <AppStat :label="t('defaultChat')" :value="panel.options.default_chat_id || '—'" />
        <AppStat :label="t('polling')" :value="t(panel.options.poll_enabled === false ? 'disabled' : 'enabled')" :detail="panel.options.poll_enabled === false ? '' : (panel.options.poll_interval_seconds ?? 15) + ' s'" />
        <AppStat :label="t('allowed')" :value="panel.options.allowed_chat_ids || t('allChats')" />
      </div>
    </AppCard>
    <AppTabs v-model="tab" :label="t('title')" :tabs="tabs">
      <template #compose>
        <AppCard :title="t('compose')">
          <fieldset :disabled="panel.disabled">
            <div class="source-grid">
              <div><AppInput v-model="chatId" :label="t('chatId')" :placeholder="panel.options.default_chat_id || ''" /></div>
              <div class="source-field"><span class="field-label">{{ t('compose') }}</span><AppSelect v-model="mode" :label="t('compose')" :options="modes" :disabled="panel.disabled" /></div>
            </div>
            <template v-if="mode === 'send_message'">
              <div><AppTextarea v-model="text" :label="t('text')" rows="5" maxlength="4096" /></div>
            </template>
            <template v-if="mode === 'send_photo' || mode === 'send_document'">
              <div><AppInput v-model="media" :label="t(mode === 'send_photo' ? 'photo' : 'document')" /></div>
              <div><AppTextarea v-model="caption" :label="t('caption')" rows="3" maxlength="1024" /></div>
            </template>
            <AppAccordion v-if="['send_message','send_photo','send_document'].includes(mode)" v-model:open="advanced" :label="t('messageOptions')">
              <div class="source-stack">
                <div v-if="mode === 'send_message' || mode === 'send_photo'" class="source-field"><span class="field-label">{{ t('parseMode') }}</span><AppSelect v-model="parseMode" :label="t('parseMode')" :options="formats" :disabled="panel.disabled" /></div>
                <template v-if="mode === 'send_message'">
                  <div><AppInput v-model.number="replyTo" type="number" min="0" step="1" :label="t('replyTo')" /></div>
                  <div><AppTextarea v-model="keyboard" :label="t('buttons')" rows="3" spellcheck="false" placeholder='[[{"text":"Toggle","callback_data":"toggle"}]]' /></div>
                </template>
                <label><AppCheckbox v-model="silent" /> {{ t('silent') }}</label>
              </div>
            </AppAccordion>
            <div v-if="mode === 'send_location'" class="source-grid">
              <div><AppInput v-model="latitude" type="number" min="-90" max="90" step="any" :label="t('latitude')" /></div>
              <div><AppInput v-model="longitude" type="number" min="-180" max="180" step="any" :label="t('longitude')" /></div>
            </div>
            <div v-if="mode === 'send_chat_action'" class="source-field"><span class="field-label">{{ t('chatAction') }}</span><AppSelect v-model="chatAction" :label="t('chatAction')" :options="chatActions" :disabled="panel.disabled" /></div>
            <div class="source-actions"><AppButton variant="primary" :disabled="panel.disabled || !canSend" @click="send">{{ modes.find(item => item.value === mode)?.label }}</AppButton></div>
          </fieldset>
        </AppCard>
      </template>
      <template #inbox>
        <div class="source-stack">
          <AppCard :title="t('latest')">
            <div class="source-grid">
              <AppStat :label="t('from')" :value="panel.ports.last_from || '—'" />
              <AppStat :label="t('chatId')" :value="panel.ports.last_chat_id || '—'" />
              <AppStat :label="t('newCount')" :value="panel.ports.new_count ?? '—'" />
            </div>
            <pre class="source-output" tabindex="0">{{ latest }}</pre>
          </AppCard>
          <AppCard :title="t('recent')">
            <div class="source-actions">
              <div><AppInput v-model.number="limit" type="number" min="1" max="100" step="1" :label="t('limit')" :disabled="panel.disabled" /></div>
              <AppButton variant="primary" :disabled="panel.disabled || !validLimit" @click="poll">{{ t('poll') }}</AppButton>
            </div>
            <AppEmptyState v-if="!messages.length" :description="t('noMessages')" />
            <ul v-else class="source-list">
              <li v-for="message in [...messages].reverse()" :key="message.update_id" class="source-stack">
                <div class="source-actions"><strong>{{ message.from_user || message.username || message.chat_id }}</strong><AppText variant="muted">{{ date(message.date) }} · {{ message.chat_id }}</AppText></div>
                <p class="telegram-message">{{ message.text }}</p>
                <AppButton :disabled="panel.disabled" @click="useMessage(message)">{{ t('manage') }}</AppButton>
              </li>
            </ul>
          </AppCard>
        </div>
      </template>
      <template #manage>
        <div class="source-split">
          <AppCard :title="t('manage')">
            <fieldset :disabled="panel.disabled">
              <div><AppInput v-model="chatId" :label="t('chatId')" /></div>
              <AppButton :disabled="panel.disabled || !hasChat" @click="run('get_chat', { chat_id: chatId.trim() })">{{ t('chatInfo') }}</AppButton>
              <div><AppInput v-model.number="messageId" type="number" min="1" step="1" :label="t('messageId')" /></div>
              <div><AppTextarea v-model="editText" :label="t('text')" rows="3" /></div>
              <div class="source-field"><span class="field-label">{{ t('parseMode') }}</span><AppSelect v-model="parseMode" :label="t('parseMode')" :options="formats" :disabled="panel.disabled" /></div>
              <div class="source-actions">
                <AppButton variant="primary" :disabled="panel.disabled || !hasChat || !hasMessageId || !editText.trim()" @click="run('edit_message', { chat_id: chatId.trim(), message_id: Number(messageId), text: editText, parse_mode: parseMode })">{{ t('edit') }}</AppButton>
                <AppButton variant="danger" :disabled="panel.disabled || !hasChat || !hasMessageId" @click="confirming = 'delete_message'">{{ t('delete') }}</AppButton>
              </div>
            </fieldset>
          </AppCard>
          <AppCard :title="t('answer')">
            <fieldset :disabled="panel.disabled">
              <div><AppInput v-model="callbackId" :label="t('callbackId')" /></div>
              <div><AppTextarea v-model="callbackText" :label="t('text')" rows="3" maxlength="200" /></div>
              <label><AppCheckbox v-model="showAlert" /> {{ t('alert') }}</label>
              <AppButton :disabled="panel.disabled || !callbackId.trim()" @click="run('answer_callback', { callback_query_id: callbackId.trim(), text: callbackText, show_alert: showAlert })">{{ t('answer') }}</AppButton>
            </fieldset>
          </AppCard>
        </div>
      </template>
      <template #settings>
        <div class="source-split">
          <AppCard :title="t('commands')">
            <fieldset :disabled="panel.disabled">
              <div><AppTextarea v-model="commands" :label="t('commandsJson')" rows="8" spellcheck="false" /></div>
              <div class="source-actions">
                <AppButton :disabled="panel.disabled" @click="getCommands">{{ t('getCommands') }}</AppButton>
                <AppButton variant="primary" :disabled="panel.disabled" @click="setCommands">{{ t('setCommands') }}</AppButton>
              </div>
            </fieldset>
          </AppCard>
          <AppCard :title="t('webhook')" :description="t('webhookHint')">
            <fieldset :disabled="panel.disabled">
              <div><AppInput v-model="webhookUrl" :label="t('webhookUrl')" type="url" /></div>
              <div class="space-y-2">
                <AppInput v-if="!webhookCredential" v-model="webhookSecret" :label="t('secret')" type="password" autocomplete="off" />
                <AppButton @click="sendPanelMessage('selectCredential', { id: 1, action: 'set_webhook', field: 'secret_token' })">
                  {{ t(webhookCredential ? 'credentialSelected' : 'selectCredential') }}
                </AppButton>
                <AppButton v-if="webhookCredential" @click="webhookCredential = ''">{{ t('clearCredential') }}</AppButton>
              </div>
              <label><AppCheckbox v-model="dropUpdates" /> {{ t('dropUpdates') }}</label>
              <div class="source-actions">
                <AppButton :disabled="panel.disabled" @click="getWebhook">{{ t('getWebhook') }}</AppButton>
                <AppButton variant="primary" :disabled="panel.disabled || !webhookUrl.startsWith('https://')" @click="setWebhook">{{ t('setWebhook') }}</AppButton>
                <AppButton variant="danger" :disabled="panel.disabled" @click="confirming = 'delete_webhook'">{{ t('deleteWebhook') }}</AppButton>
              </div>
            </fieldset>
          </AppCard>
        </div>
      </template>
    </AppTabs>
    <AppCard :title="t('result')">
      <AppEmptyState v-if="lastResult === undefined" :description="t('noResult')" />
      <pre v-else class="source-output" tabindex="0">{{ JSON.stringify(lastResult, null, 2) }}</pre>
    </AppCard>
  </main>
  <AppDialog v-model:open="confirmOpen" :label="t(confirming === 'delete_message' ? 'delete' : 'deleteWebhook')">
    <div class="source-stack">
      <p>{{ t(confirming === 'delete_message' ? 'deletePrompt' : 'deleteWebhookPrompt') }}</p>
      <div class="source-actions">
        <AppButton :disabled="panel.disabled" @click="confirming = ''">{{ t('cancel') }}</AppButton>
        <AppButton variant="danger" :disabled="panel.disabled" @click="confirmAction">{{ t('confirm') }}</AppButton>
      </div>
    </div>
  </AppDialog>
</template>

<style>
.telegram-message { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
