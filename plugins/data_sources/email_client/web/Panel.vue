<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from 'vue'

const {
  AppAlert,
  AppToast,
  AppBadge,
  AppButton,
  AppCheckbox,
  AppDialog,
  AppDivider,
  AppEmptyState,
  AppFlex,
  AppIconButton,
  AppInput,
  AppList,
  AppLoader,
  AppTabs,
  AppText,
  AppTextarea,
  onPanelMessage,
  usePluginI18n,
  sendPanelMessage,
} = window.PinPilotUI

const { locale, t } = usePluginI18n()
const ready = ref(false)
const available = ref(true)
const busy = ref(false)
const loadingMessage = ref(false)
const inboxRefreshPending = ref(false)
const pendingDelete = ref(null)
const activeTab = ref('mail')
const services = reactive({ calendar: true, contacts: true, notes: true })
const account = reactive({ email: '', provider: 'gmail', defaultFolder: 'INBOX' })

const folders = ref([])
const activeFolder = ref('INBOX')
const searchQuery = ref('')
const unreadOnly = ref(false)
const page = ref(1)
const total = ref(0)
const unreadCount = ref(0)
const hasMore = ref(false)
const mailList = ref([])
const selectedUid = ref('')
const selectedMessage = ref(null)
const bodyMode = ref('plain')
const notice = ref('')
const errorText = ref('')

const events = ref([])
const eventsLoaded = ref(false)
const eventSearch = ref('')
const eventOpen = ref(false)
const eventDraft = reactive({ summary: '', start: '', end: '', location: '', description: '' })

const contacts = ref([])
const contactsLoaded = ref(false)
const contactSearch = ref('')
const contactOpen = ref(false)
const contactDraft = reactive({ name: '', email: '', phone: '', org: '', note: '' })

const notes = ref([])
const notesLoaded = ref(false)
const activeNoteUid = ref('')
const noteDraft = reactive({ uid: '', title: '', body: '' })

const composeOpen = ref(false)
const deleteOpen = ref(false)
const showCcBcc = ref(false)
const deletePermanent = ref(false)
const compose = reactive({
  mode: 'new',
  to: '',
  cc: '',
  bcc: '',
  subject: '',
  body: '',
  isHtml: false,
  inReplyTo: '',
  references: '',
})

let sequence = 0
const pending = new Map()

const disabled = computed(() => !ready.value || !available.value || busy.value || loadingMessage.value)

const availableTabs = computed(() => {
  const list = [{ value: 'mail', label: t('tabMail') }]
  if (services.calendar) list.push({ value: 'calendar', label: t('tabCalendar') })
  if (services.contacts) list.push({ value: 'contacts', label: t('tabContacts') })
  if (services.notes) list.push({ value: 'notes', label: t('tabNotes') })
  return list
})

const folderItems = computed(() => folders.value.map(f => ({ id: f.name, title: f.name })))
const messageItems = computed(() => mailList.value.map(m => ({ ...m, id: m.uid, title: m.subject })))
const noteItems = computed(() => notes.value.map(n => ({ ...n, id: n.uid })))

const filteredEvents = computed(() => {
  const q = eventSearch.value.trim().toLowerCase()
  const list = q
    ? events.value.filter(ev =>
      [ev.summary, ev.location, ev.description, ev.start].some(val => (val || '').toLowerCase().includes(q)),
    )
    : events.value
  return list.map((ev, idx) => ({ ...ev, id: ev.uid || ev.href || idx, title: ev.summary }))
})

const filteredContacts = computed(() => {
  const q = contactSearch.value.trim().toLowerCase()
  const list = q
    ? contacts.value.filter(c =>
      [c.name, c.email, c.phone, c.org].some(val => (val || '').toLowerCase().includes(q)),
    )
    : contacts.value
  return list.map((c, idx) => ({ ...c, id: c.uid || c.href || idx, title: c.name || c.email }))
})

function request(type, payload) {
  const id = ++sequence
  return new Promise((resolve, reject) => {
    const timeout = type === 'action' ? setTimeout(() => {
      pending.delete(id)
      reject(new Error(t('operationFailed')))
    }, 60_000) : undefined
    pending.set(id, { resolve, reject, timeout })
    sendPanelMessage(type, { id, ...payload })
  })
}

function action(name, parameters = {}) {
  return request('action', { action: name, parameters }).then(reply => reply.result)
}

async function run(task) {
  if (disabled.value) return
  busy.value = true
  notice.value = ''
  errorText.value = ''
  try {
    await task()
  } catch (err) {
    errorText.value = err?.message || t('operationFailed')
  } finally {
    busy.value = false
  }
}

function sanitizeHtml(raw) {
  if (!raw) return ''
  const doc = new DOMParser().parseFromString(raw, 'text/html')
  const blocked = doc.querySelectorAll('script, style, iframe, object, embed, link, meta, base')
  blocked.forEach(node => node.remove())
  for (const el of doc.body.querySelectorAll('*')) {
    for (const attr of [...el.attributes]) {
      const name = attr.name.toLowerCase()
      const val = attr.value.trim().toLowerCase()
      if (name.startsWith('on') || ((name === 'href' || name === 'src') && val.startsWith('javascript:'))) {
        el.removeAttribute(attr.name)
      }
    }
    if (el.tagName === 'A') {
      el.setAttribute('target', '_blank')
      el.setAttribute('rel', 'noopener noreferrer')
    }
  }
  return doc.body.innerHTML
}

const safeHtml = computed(() => sanitizeHtml(selectedMessage.value?.html_body || ''))

function formatDate(iso) {
  if (!iso) return ''
  const parsed = new Date(iso)
  if (Number.isNaN(parsed.getTime())) return iso
  return parsed.toLocaleString(locale.value, { dateStyle: 'medium', timeStyle: 'short' })
}

function formatEventDate(raw) {
  if (!raw) return ''
  const dateOnly = /^(\d{4})(\d{2})(\d{2})$/.exec(raw.trim())
  if (dateOnly) {
    const parsed = new Date(Number(dateOnly[1]), Number(dateOnly[2]) - 1, Number(dateOnly[3]))
    return parsed.toLocaleDateString(locale.value, { dateStyle: 'medium' })
  }
  const dateTime = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})(Z?)$/.exec(raw.trim())
  if (dateTime) {
    const iso = `${dateTime[1]}-${dateTime[2]}-${dateTime[3]}T${dateTime[4]}:${dateTime[5]}:${dateTime[6]}${dateTime[7]}`
    return formatDate(iso)
  }
  return formatDate(raw)
}

function formatSize(bytes) {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

async function loadFolders() {
  const result = await action('list_folders')
  folders.value = result.folders || []
  const match = folders.value.find(f => f.name.toLowerCase() === activeFolder.value.toLowerCase())
  if (match) activeFolder.value = match.name
}

async function loadMessages(targetPage = 1) {
  const result = await action('list_messages', {
    folder: activeFolder.value,
    search: searchQuery.value.trim(),
    unread_only: unreadOnly.value,
    limit: 25,
    page: targetPage,
  })
  mailList.value = result.messages || []
  total.value = result.total || 0
  unreadCount.value = result.unread_count || 0
  page.value = result.page || targetPage
  hasMore.value = Boolean(result.has_more)
}

async function refreshMail() {
  await run(async () => {
    await loadFolders()
    await loadMessages(1)
  })
}

async function selectFolder(name) {
  if (disabled.value || name === activeFolder.value) return
  activeFolder.value = name
  selectedUid.value = ''
  selectedMessage.value = null
  mailList.value = []
  await run(() => loadMessages(1))
}

async function openMessage(item) {
  if (disabled.value) return
  selectedUid.value = item.uid
  loadingMessage.value = true
  errorText.value = ''
  try {
    const result = await action('read_message', {
      folder: activeFolder.value,
      uid: item.uid,
      mark_read: true,
    })
    selectedMessage.value = result.message
    bodyMode.value = result.message?.text_body ? 'plain' : 'html'
    if (!item.seen) {
      const target = mailList.value.find(m => m.uid === item.uid)
      if (target) target.seen = true
      unreadCount.value = Math.max(0, unreadCount.value - 1)
    }
  } catch (err) {
    errorText.value = err?.message || t('operationFailed')
  } finally {
    loadingMessage.value = false
  }
}

async function toggleFlag(item, field) {
  const nextVal = !item[field]
  await run(async () => {
    const res = await action('update_flags', {
      folder: activeFolder.value,
      uid: item.uid,
      [field]: nextVal,
    })
    const target = mailList.value.find(m => m.uid === item.uid)
    if (target) {
      target.seen = res.seen
      target.flagged = res.flagged
    }
    if (selectedMessage.value?.uid === item.uid) {
      selectedMessage.value.seen = res.seen
      selectedMessage.value.flagged = res.flagged
    }
    if (field === 'seen') {
      unreadCount.value = Math.max(0, unreadCount.value + (res.seen ? -1 : 1))
    }
  })
}

async function testConn() {
  await run(async () => {
    const res = await action('test_connection')
    notice.value = t('connectionOk', [res.email_address || account.email])
  })
}

function openCompose(mode = 'new', prefillTo = '') {
  compose.mode = mode
  compose.bcc = ''
  compose.isHtml = false
  showCcBcc.value = false
  if (mode === 'new' || !selectedMessage.value) {
    compose.to = prefillTo
    compose.cc = ''
    compose.subject = ''
    compose.body = ''
    compose.inReplyTo = ''
    compose.references = ''
  } else {
    const msg = selectedMessage.value
    const quoteHeader = `\n\n--- ${formatDate(msg.date)} · ${msg.from} ---\n`
    const quoted = quoteHeader + (msg.text_body || '')
    if (mode === 'reply') {
      compose.to = msg.from || ''
      compose.cc = ''
      compose.subject = msg.subject.toLowerCase().startsWith('re:') ? msg.subject : `Re: ${msg.subject}`
      compose.body = quoted
      compose.inReplyTo = msg.message_id || ''
      compose.references = [msg.references, msg.message_id].filter(Boolean).join(' ')
    } else if (mode === 'replyAll') {
      compose.to = msg.from || ''
      compose.cc = msg.cc || ''
      showCcBcc.value = Boolean(compose.cc)
      compose.subject = msg.subject.toLowerCase().startsWith('re:') ? msg.subject : `Re: ${msg.subject}`
      compose.body = quoted
      compose.inReplyTo = msg.message_id || ''
      compose.references = [msg.references, msg.message_id].filter(Boolean).join(' ')
    } else if (mode === 'forward') {
      compose.to = ''
      compose.cc = ''
      compose.subject = msg.subject.toLowerCase().startsWith('fwd:') ? msg.subject : `Fwd: ${msg.subject}`
      compose.body = quoted
      compose.inReplyTo = ''
      compose.references = ''
    }
  }
  composeOpen.value = true
}

async function sendCompose() {
  await run(async () => {
    await action('send_email', {
      to: compose.to.trim(),
      cc: compose.cc.trim(),
      bcc: compose.bcc.trim(),
      subject: compose.subject.trim(),
      body: compose.body,
      is_html: compose.isHtml,
      in_reply_to: compose.inReplyTo,
      references: compose.references,
    })
    composeOpen.value = false
    notice.value = t('sentNotice', [compose.to.trim()])
  })
}

function promptDelete() {
  if (!selectedMessage.value) return
  deletePermanent.value = false
  deleteOpen.value = true
}

async function confirmDelete() {
  if (!selectedMessage.value) return
  const uid = selectedMessage.value.uid
  deleteOpen.value = false
  await run(async () => {
    await action('delete_message', {
      folder: activeFolder.value,
      uid,
      permanent: deletePermanent.value,
    })
    selectedUid.value = ''
    selectedMessage.value = null
    notice.value = t('deleted')
    await loadMessages(page.value)
  })
}

function toggleUnreadFilter() {
  unreadOnly.value = !unreadOnly.value
  run(() => loadMessages(1))
}

function clearSearch() {
  searchQuery.value = ''
  unreadOnly.value = false
  run(() => loadMessages(1))
}

async function loadEvents() {
  await run(async () => {
    const res = await action('list_events')
    events.value = res.events || []
    eventsLoaded.value = true
  })
}

function openNewEvent() {
  eventDraft.summary = ''
  const now = new Date()
  eventDraft.start = new Date(now.getTime() - now.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
  eventDraft.end = ''
  eventDraft.location = ''
  eventDraft.description = ''
  eventOpen.value = true
}

async function saveEvent() {
  await run(async () => {
    await action('create_event', { ...eventDraft })
    eventOpen.value = false
    notice.value = t('eventCreated')
    const res = await action('list_events')
    events.value = res.events || []
  })
}

async function removeEvent(ev) {
  await run(async () => {
    await action('delete_event', { href: ev.href })
    notice.value = t('eventDeleted')
    events.value = events.value.filter(item => item.href !== ev.href)
  })
}

async function loadContacts() {
  await run(async () => {
    const res = await action('list_contacts')
    contacts.value = res.contacts || []
    contactsLoaded.value = true
  })
}

function openNewContact() {
  contactDraft.name = ''
  contactDraft.email = ''
  contactDraft.phone = ''
  contactDraft.org = ''
  contactDraft.note = ''
  contactOpen.value = true
}

async function createContact() {
  await run(async () => {
    await action('save_contact', { ...contactDraft })
    contactOpen.value = false
    notice.value = t('contactSaved')
    const res = await action('list_contacts')
    contacts.value = res.contacts || []
  })
}

async function removeContact(contact) {
  await run(async () => {
    await action('delete_contact', { href: contact.href })
    notice.value = t('contactDeleted')
    contacts.value = contacts.value.filter(item => item.href !== contact.href)
  })
}

function emailContact(contact) {
  activeTab.value = 'mail'
  openCompose('new', contact.email)
}

async function loadNotes() {
  await run(async () => {
    const res = await action('list_notes')
    notes.value = res.notes || []
    notesLoaded.value = true
  })
}

function selectNote(note) {
  activeNoteUid.value = note.uid
  noteDraft.uid = note.uid
  noteDraft.title = note.title
  noteDraft.body = note.body
}

function startNewNote() {
  activeNoteUid.value = '__new__'
  noteDraft.uid = ''
  noteDraft.title = ''
  noteDraft.body = ''
}

async function saveCurrentNote() {
  await run(async () => {
    await action('save_note', {
      uid: noteDraft.uid,
      title: noteDraft.title.trim(),
      body: noteDraft.body,
    })
    notice.value = t('noteSaved')
    const res = await action('list_notes')
    notes.value = res.notes || []
    if (notes.value.length) selectNote(notes.value[0])
  })
}

async function removeCurrentNote() {
  if (!noteDraft.uid) return
  const uid = noteDraft.uid
  await run(async () => {
    await action('delete_note', { uid })
    activeNoteUid.value = ''
    noteDraft.uid = ''
    noteDraft.title = ''
    noteDraft.body = ''
    notice.value = t('noteDeleted')
    notes.value = notes.value.filter(item => item.uid !== uid)
  })
}

async function confirmItemDelete() {
  if (disabled.value || !pendingDelete.value) return
  await pendingDelete.value.action()
  pendingDelete.value = null
}

watch(activeTab, tab => {
  if (!ready.value || !available.value) return
  if (tab === 'calendar' && !eventsLoaded.value) loadEvents()
  else if (tab === 'contacts' && !contactsLoaded.value) loadContacts()
  else if (tab === 'notes' && !notesLoaded.value) loadNotes()
})

watch([disabled, activeTab, activeFolder, inboxRefreshPending], () => {
  if (!inboxRefreshPending.value || disabled.value || activeTab.value !== 'mail' ||
      activeFolder.value.toLowerCase() !== account.defaultFolder.toLowerCase()) return
  inboxRefreshPending.value = false
  run(async () => {
    if (!folders.value.length) await loadFolders()
    await loadMessages(page.value)
  })
})

function handleMessage(data) {
  if (data.type === 'init') {
    document.title = t('title')
    account.email = data.options?.email_address || ''
    account.provider = data.options?.provider || 'gmail'
    account.defaultFolder = data.options?.default_folder || 'INBOX'
    services.calendar = data.options?.enable_calendar !== false
    services.contacts = data.options?.enable_contacts !== false
    services.notes = data.options?.enable_notes !== false
    activeFolder.value = account.defaultFolder
    ready.value = true
    refreshMail()
  } else if (data.type === 'locale') {
    document.title = t('title')
  } else if (data.type === 'state') {
    const wasDown = !available.value
    available.value = data.state?.available !== false
    if (wasDown && available.value && ready.value) inboxRefreshPending.value = true
  } else if (data.type === 'event' && data.event === 'email_received' &&
      data.payload?.folder?.toLowerCase() === account.defaultFolder.toLowerCase()) {
    inboxRefreshPending.value = true
  } else if ((data.type === 'actionResult' || data.type === 'error') && pending.has(data.id)) {
    const entry = pending.get(data.id)
    clearTimeout(entry.timeout)
    pending.delete(data.id)
    if (data.type === 'error') entry.reject(new Error(data.message || t('operationFailed')))
    else entry.resolve(data)
  }
}

const stopListening = onPanelMessage(handleMessage)
onBeforeUnmount(() => {
  stopListening()
  for (const entry of pending.values()) clearTimeout(entry.timeout)
  pending.clear()
})
// Native form submission is blocked by the plugin sandbox.
function submitPanelForm(event, task) {
  if (event instanceof KeyboardEvent && (!(event.target instanceof HTMLInputElement) || event.isComposing)) return
  event.preventDefault()
  if (event.currentTarget.closest('form')?.reportValidity()) task()
}
</script>

<template>
  <fieldset class="mail-shell" :disabled="disabled" :aria-busy="busy">
    <header class="mail-header">
      <div class="account-meta">
        <AppText as="h1" variant="heading" class="account-title">{{ account.email || t('title') }}</AppText>
        <AppFlex>
          <AppBadge :label="account.provider" tone="neutral" />
          <AppBadge :label="t('unreadBadge', [unreadCount])" tone="accent" />
        </AppFlex>
      </div>
    </header>

    <AppAlert v-if="!available" class="banner" urgent :message="t('unavailable')" />
    <AppAlert
      v-if="errorText"
      class="banner error-banner"
      urgent
      :message="errorText"
      :dismiss-label="t('cancel')"
      @dismiss="errorText = ''"
    />
    <AppToast
      v-if="notice"
      :key="notice"
      :duration="3500"
      class="banner notice-banner"
      :message="notice"
      :dismiss-label="t('cancel')"
      @dismiss="notice = ''"
    />

    <AppTabs v-model="activeTab" class="service-tabs" :label="t('services')" :tabs="availableTabs">
      <template #actions>
        <AppFlex v-if="activeTab === 'mail'">
          <AppButton @click="refreshMail">{{ t('refresh') }}</AppButton>
          <AppButton variant="primary" @click="openCompose('new')">{{ t('compose') }}</AppButton>
        </AppFlex>
        <AppFlex v-else-if="activeTab === 'calendar'">
          <AppButton @click="loadEvents">{{ t('refresh') }}</AppButton>
          <AppButton variant="primary" @click="openNewEvent">{{ t('newEvent') }}</AppButton>
        </AppFlex>
        <AppFlex v-else-if="activeTab === 'contacts'">
          <AppButton @click="loadContacts">{{ t('refresh') }}</AppButton>
            <AppButton variant="primary" @click="openNewContact">{{ t('newContact') }}</AppButton>
        </AppFlex>
        <AppFlex v-else-if="activeTab === 'notes'">
          <AppButton @click="loadNotes">{{ t('refresh') }}</AppButton>
          <AppButton variant="primary" @click="startNewNote">{{ t('newNote') }}</AppButton>
        </AppFlex>
        <AppButton @click="testConn">{{ t('testConnection') }}</AppButton>
      </template>

      <template #mail>
        <div class="mail-grid">
          <aside class="pane folders-pane" :aria-label="t('folders')">
            <AppText as="h2" variant="heading" class="pane-title">{{ t('folders') }}</AppText>
            <AppList v-if="folderItems.length" :items="folderItems" class="mail-list folder-list pane-scroll">
              <template #item="{ item }">
                <AppButton
                  variant="ghost"
                  class="folder-item"
                  :class="{ active: item.title.toLowerCase() === activeFolder.toLowerCase() }"
                  @click="selectFolder(item.title)"
                >
                  {{ item.title }}
                </AppButton>
              </template>
            </AppList>
            <div v-else class="pane-scroll pane-center">
              <AppLoader v-if="busy" :label="t('loading')" />
              <AppEmptyState v-else :description="t('noFolders')" />
            </div>
          </aside>

          <section class="pane list-pane" :aria-label="t('messages')">
            <header class="reader-header">
              <AppText as="h2" variant="heading">{{ activeFolder }}</AppText>

            </header>
            <div class="search-bar">
              <AppInput
                v-model="searchQuery"
                class="search-input"
                type="search"
                :aria-label="t('searchPlaceholder')"
                :placeholder="t('searchPlaceholder')"
                @keydown.enter.prevent="run(() => loadMessages(1))"
              />
              <AppButton @click="run(() => loadMessages(1))">{{ t('search') }}</AppButton>
              <AppButton
                :variant="unreadOnly ? 'primary' : 'neutral'"
                @click="toggleUnreadFilter"
              >
                {{ t('unreadOnly') }}
              </AppButton>
              <AppButton v-if="searchQuery || unreadOnly" variant="ghost" @click="clearSearch">
                {{ t('clear') }}
              </AppButton>
            </div>

            <AppList v-if="messageItems.length" :items="messageItems" class="mail-list message-list pane-scroll">
              <template #item="{ item }">
                <div class="message-row" :class="{ selected: item.uid === selectedUid, unread: !item.seen }">
                  <AppButton variant="ghost" class="message-hit" @click="openMessage(item)">
                    <div class="row-top">
                      <AppText as="span" variant="body" class="sender">
                        <span v-if="!item.seen" class="unread-dot" aria-hidden="true"></span>
                        {{ item.from || t('unknownSender') }}
                      </AppText>
                      <AppText as="span" variant="muted" class="date">{{ formatDate(item.date) }}</AppText>
                    </div>
                    <div class="row-subject">
                      <AppText as="span" variant="body" class="subject-text">{{ item.subject }}</AppText>
                      <AppText v-if="item.has_attachments" as="span" variant="muted" :aria-label="t('attachments')">📎</AppText>
                    </div>
                  </AppButton>
                  <AppIconButton
                    class="star-btn"
                    :class="{ starred: item.flagged }"
                    :aria-label="item.flagged ? t('unstar') : t('star')"
                    @click.stop="toggleFlag(item, 'flagged')"
                  >
                    {{ item.flagged ? '★' : '☆' }}
                  </AppIconButton>
                </div>
              </template>
            </AppList>
            <div v-else class="pane-scroll pane-center">
              <AppLoader v-if="busy" :label="t('loading')" />
              <AppEmptyState v-else :description="t('noMessages')" />
            </div>

            <footer class="list-footer">
              <AppText as="span" variant="muted">{{ t('page', [page, total]) }}</AppText>
              <AppFlex>
                <AppButton :disabled="page <= 1" @click="run(() => loadMessages(page - 1))">
                  {{ t('previous') }}
                </AppButton>
                <AppButton :disabled="!hasMore" @click="run(() => loadMessages(page + 1))">
                  {{ t('next') }}
                </AppButton>
              </AppFlex>
            </footer>
          </section>

          <section class="pane reader-pane">
            <div v-if="loadingMessage" class="pane-scroll pane-center">
              <AppLoader :label="t('loading')" />
            </div>
            <div v-else-if="selectedMessage" class="reader-scroll pane-scroll">
              <header class="reader-header">
                <AppText as="h2" variant="heading">{{ selectedMessage.subject }}</AppText>
                <AppFlex>
                  <AppButton @click="openCompose('reply')">{{ t('reply') }}</AppButton>
                  <AppButton @click="openCompose('replyAll')">{{ t('replyAll') }}</AppButton>
                  <AppButton @click="openCompose('forward')">{{ t('forward') }}</AppButton>
                  <AppButton @click="toggleFlag(selectedMessage, 'seen')">
                    {{ selectedMessage.seen ? t('markUnread') : t('markRead') }}
                  </AppButton>
                  <AppButton variant="danger" @click="promptDelete">{{ t('delete') }}</AppButton>
                </AppFlex>
              </header>

              <dl class="meta-card">
                <div><dt>{{ t('from') }}</dt><dd>{{ selectedMessage.from }}</dd></div>
                <div><dt>{{ t('to') }}</dt><dd>{{ selectedMessage.to }}</dd></div>
                <div v-if="selectedMessage.cc"><dt>{{ t('cc') }}</dt><dd>{{ selectedMessage.cc }}</dd></div>
                <div><dt>{{ t('date') }}</dt><dd>{{ formatDate(selectedMessage.date) }}</dd></div>
              </dl>

              <AppFlex v-if="selectedMessage.attachments?.length">
                <AppText as="span" variant="label">{{ t('attachments') }}</AppText>
                <AppBadge
                  v-for="(att, idx) in selectedMessage.attachments"
                  :key="idx"
                  :label="`${att.filename} (${formatSize(att.size)})`"
                  tone="neutral"
                />
              </AppFlex>

              <AppFlex v-if="selectedMessage.text_body && selectedMessage.html_body">
                <AppButton
                  :variant="bodyMode === 'plain' ? 'primary' : 'neutral'"
                  @click="bodyMode = 'plain'"
                >
                  {{ t('viewPlain') }}
                </AppButton>
                <AppButton
                  :variant="bodyMode === 'html' ? 'primary' : 'neutral'"
                  @click="bodyMode = 'html'"
                >
                  {{ t('viewHtml') }}
                </AppButton>
              </AppFlex>

              <AppDivider />

              <div class="email-body">
                <div v-if="bodyMode === 'html' && safeHtml" class="html-body" v-html="safeHtml"></div>
                <pre v-else-if="selectedMessage.text_body" class="plain-body">{{ selectedMessage.text_body }}</pre>
                <div v-else-if="safeHtml" class="html-body" v-html="safeHtml"></div>
                <AppEmptyState v-else :description="t('noBody')" />
              </div>
            </div>
            <div v-else class="pane-scroll pane-center">
              <AppEmptyState :description="t('selectMessage')" />
            </div>
          </section>
        </div>
      </template>

      <template v-if="services.calendar" #calendar>
        <section class="pane single-pane">
          <div class="toolbar-row">
            <AppText as="h2" variant="heading">{{ t('tabCalendar') }}</AppText>
            <div class="actions">
              <AppInput
                id="calendar_search"
                v-model="eventSearch"
                class="toolbar-search"
                type="search"
                :aria-label="t('searchEvents')"
                :placeholder="t('searchEvents')"
            />
            </div>
          </div>
          <AppList v-if="filteredEvents.length" :items="filteredEvents" class="mail-list item-list pane-scroll">
            <template #item="{ item }">
              <div class="card-row">
                <div class="card-row-main">
                  <AppText as="h3" variant="heading">{{ item.summary }}</AppText>
                  <AppText as="p" variant="muted">{{ formatEventDate(item.start) }}<span v-if="item.end"> → {{ formatEventDate(item.end) }}</span></AppText>
                  <AppText v-if="item.location" as="p" variant="muted">{{ item.location }}</AppText>
                  <AppText v-if="item.description" as="p" variant="body">{{ item.description }}</AppText>
                </div>
                <AppButton variant="danger" @click="pendingDelete = { title: item.summary, action: () => removeEvent(item) }">{{ t('delete') }}</AppButton>
              </div>
            </template>
          </AppList>
          <div v-else class="pane-scroll pane-center">
            <AppLoader v-if="busy" :label="t('loading')" />
            <AppEmptyState v-else :description="t('noEvents')" />
          </div>
        </section>
      </template>

      <template v-if="services.contacts" #contacts>
        <section class="pane single-pane">
          <div class="toolbar-row">
            <AppText as="h2" variant="heading">{{ t('tabContacts') }}</AppText>
            <div class="actions">
              <AppInput
                id="contacts_search"
                v-model="contactSearch"
                class="toolbar-search"
                type="search"
                :aria-label="t('searchContacts')"
                :placeholder="t('searchContacts')"
              />
            </div>
          </div>
          <AppList v-if="filteredContacts.length" :items="filteredContacts" class="mail-list item-list pane-scroll">
            <template #item="{ item }">
              <div class="card-row">
                <div class="card-row-main">
                  <AppText as="h3" variant="heading">{{ item.name || item.email }}</AppText>
                  <AppText v-if="item.email" as="p" variant="muted">{{ item.email }}</AppText>
                  <AppText v-if="item.phone" as="p" variant="muted">{{ item.phone }}</AppText>
                  <AppBadge v-if="item.org" :label="item.org" tone="neutral" />
                </div>
                <AppFlex>
                  <AppButton v-if="item.email" @click="emailContact(item)">{{ t('emailContact') }}</AppButton>
                  <AppButton variant="danger" @click="pendingDelete = { title: item.name || item.email, action: () => removeContact(item) }">{{ t('delete') }}</AppButton>
                </AppFlex>
              </div>
            </template>
          </AppList>
          <div v-else class="pane-scroll pane-center">
            <AppLoader v-if="busy" :label="t('loading')" />
            <AppEmptyState v-else :description="t('noContacts')" />
          </div>
        </section>
      </template>

      <template v-if="services.notes" #notes>
        <div class="notes-grid">
          <aside class="pane">
            <header class="reader-header">
              <AppText as="h2" variant="heading">{{ t('tabNotes') }}</AppText>
            </header>
            <AppList v-if="noteItems.length" :items="noteItems" class="mail-list folder-list pane-scroll">
              <template #item="{ item }">
                <AppButton
                  variant="ghost"
                  class="folder-item"
                  :class="{ active: item.uid === activeNoteUid }"
                  @click="selectNote(item)"
                >
                  {{ item.title }}
                </AppButton>
              </template>
            </AppList>
            <div v-else class="pane-scroll pane-center">
              <AppLoader v-if="busy" :label="t('loading')" />
              <AppEmptyState v-else :description="t('noNotes')" />
            </div>
          </aside>

          <section class="pane">
            <div v-if="activeNoteUid" class="reader-scroll pane-scroll">
              <label>
                <AppText as="span" variant="label">{{ t('noteTitle') }}</AppText>
                <AppInput v-model="noteDraft.title" class="dialog-input" type="text" />
              </label>
              <label class="note-body-label">
                <AppTextarea
                  v-model="noteDraft.body"
                  :aria-label="t('noteBody')"
                  class="dialog-input note-textarea"
                  :placeholder="t('noteBody')"
                />
              </label>
              <AppFlex class="end">
                <AppButton v-if="noteDraft.uid" variant="danger" @click="pendingDelete = { title: noteDraft.title, action: removeCurrentNote }">{{ t('delete') }}</AppButton>
                <AppButton variant="primary" :disabled="!noteDraft.title.trim()" @click="saveCurrentNote">{{ t('saveNote') }}</AppButton>
              </AppFlex>
            </div>
            <div v-else class="pane-scroll pane-center">
              <AppEmptyState :description="t('selectNote')" />
            </div>
          </section>
        </div>
      </template>
    </AppTabs>
  </fieldset>

  <AppDialog
    v-model:open="composeOpen"
    class="compose-dialog"
    :label="compose.mode === 'forward' ? t('forwardTitle') : compose.mode.startsWith('reply') ? t('replyTitle') : t('composeTitle')"
  >
    <template #default="{ close }">
      <form class="dialog-body" @submit.prevent @keydown.enter="submitPanelForm($event, sendCompose)">
        <AppAlert v-if="errorText" urgent :message="errorText" />
        <header class="dialog-header">
          <AppText as="h2" variant="heading">
            {{ compose.mode === 'forward' ? t('forwardTitle') : compose.mode.startsWith('reply') ? t('replyTitle') : t('composeTitle') }}
          </AppText>
          <AppButton variant="ghost" @click="close">{{ t('cancel') }}</AppButton>
        </header>
        <label>
          <AppText as="span" variant="label">{{ t('to') }}</AppText>
          <AppInput v-model="compose.to" required class="dialog-input" type="text" placeholder="name@example.com" />
        </label>
        <div v-if="!showCcBcc">
          <AppButton variant="ghost" @click="showCcBcc = true">{{ t('showCcBcc') }}</AppButton>
        </div>
        <template v-else>
          <label>
            <AppText as="span" variant="label">{{ t('cc') }}</AppText>
            <AppInput v-model="compose.cc" class="dialog-input" type="text" />
          </label>
          <label>
            <AppText as="span" variant="label">{{ t('bcc') }}</AppText>
            <AppInput v-model="compose.bcc" class="dialog-input" type="text" />
          </label>
        </template>
        <label>
          <AppText as="span" variant="label">{{ t('subject') }}</AppText>
          <AppInput v-model="compose.subject" required class="dialog-input" type="text" />
        </label>
        <label class="inline-check">
          <AppCheckbox v-model="compose.isHtml" />
          <AppText as="span" variant="body">{{ t('htmlMode') }}</AppText>
        </label>
        <label>
          <AppTextarea
            v-model="compose.body"
            :aria-label="t('bodyPlaceholder')"
            class="dialog-input compose-textarea"
            rows="10"
            :placeholder="t('bodyPlaceholder')"
          />
        </label>
        <AppFlex class="end">
          <AppButton @click="close">{{ t('cancel') }}</AppButton>
          <AppButton variant="primary" :disabled="disabled" @click="submitPanelForm($event, sendCompose)">
            {{ busy ? t('sending') : t('send') }}
          </AppButton>
        </AppFlex>
      </form>
    </template>
  </AppDialog>

  <AppDialog v-model:open="deleteOpen" alert :label="t('deleteTitle')">
    <template #default="{ close }">
      <div class="dialog-body">
        <AppText as="h2" variant="heading">{{ t('deleteTitle') }}</AppText>
        <AppText as="p" variant="body">{{ t('deletePrompt', [selectedMessage?.subject || '']) }}</AppText>
        <label class="inline-check">
          <AppCheckbox v-model="deletePermanent" />
          <AppText as="span" variant="body">{{ t('deletePermanent') }}</AppText>
        </label>
        <AppFlex class="end">
          <AppButton @click="close">{{ t('cancel') }}</AppButton>
          <AppButton variant="danger" @click="confirmDelete">{{ t('delete') }}</AppButton>
        </AppFlex>
      </div>
    </template>
  </AppDialog>

  <AppDialog v-model:open="eventOpen" :label="t('newEvent')">
    <template #default="{ close }">
      <form class="dialog-body" @submit.prevent @keydown.enter="submitPanelForm($event, saveEvent)">
        <AppAlert v-if="errorText" urgent :message="errorText" />
        <header class="dialog-header">
          <AppText as="h2" variant="heading">{{ t('newEvent') }}</AppText>
          <AppButton variant="ghost" @click="close">{{ t('cancel') }}</AppButton>
        </header>
        <label>
          <AppText as="span" variant="label">{{ t('eventTitle') }}</AppText>
          <AppInput v-model="eventDraft.summary" required class="dialog-input" type="text" />
        </label>
        <label>
          <AppText as="span" variant="label">{{ t('eventStart') }}</AppText>
          <AppInput v-model="eventDraft.start" required class="dialog-input" type="datetime-local" />
        </label>
        <label>
          <AppText as="span" variant="label">{{ t('eventEnd') }}</AppText>
          <AppInput v-model="eventDraft.end" :min="eventDraft.start" class="dialog-input" type="datetime-local" />
        </label>
        <label>
          <AppText as="span" variant="label">{{ t('eventLocation') }}</AppText>
          <AppInput v-model="eventDraft.location" class="dialog-input" type="text" />
        </label>
        <label>
          <AppText as="span" variant="label">{{ t('eventDescription') }}</AppText>
          <AppTextarea v-model="eventDraft.description" class="dialog-input" rows="4" />
        </label>
        <AppFlex class="end">
          <AppButton @click="close">{{ t('cancel') }}</AppButton>
          <AppButton variant="primary" :disabled="disabled" @click="submitPanelForm($event, saveEvent)">{{ t('newEvent') }}</AppButton>
        </AppFlex>
      </form>
    </template>
  </AppDialog>

  <AppDialog v-model:open="contactOpen" :label="t('newContact')">
    <template #default="{ close }">
      <form class="dialog-body" @submit.prevent @keydown.enter="submitPanelForm($event, createContact)">
        <AppAlert v-if="errorText" urgent :message="errorText" />
        <header class="dialog-header">
          <AppText as="h2" variant="heading">{{ t('newContact') }}</AppText>
          <AppButton variant="ghost" @click="close">{{ t('cancel') }}</AppButton>
        </header>
        <label>
          <AppText as="span" variant="label">{{ t('contactName') }}</AppText>
          <AppInput v-model="contactDraft.name" required class="dialog-input" type="text" />
        </label>
        <label>
          <AppText as="span" variant="label">{{ t('contactEmail') }}</AppText>
          <AppInput v-model="contactDraft.email" class="dialog-input" type="email" />
        </label>
        <label>
          <AppText as="span" variant="label">{{ t('contactPhone') }}</AppText>
          <AppInput v-model="contactDraft.phone" class="dialog-input" type="tel" />
        </label>
        <label>
          <AppText as="span" variant="label">{{ t('contactOrg') }}</AppText>
          <AppInput v-model="contactDraft.org" class="dialog-input" type="text" />
        </label>
        <label>
          <AppText as="span" variant="label">{{ t('contactNote') }}</AppText>
          <AppTextarea v-model="contactDraft.note" class="dialog-input" rows="3" />
        </label>
        <AppFlex class="end">
          <AppButton @click="close">{{ t('cancel') }}</AppButton>
          <AppButton variant="primary" :disabled="disabled" @click="submitPanelForm($event, createContact)">{{ t('newContact') }}</AppButton>
        </AppFlex>
      </form>
    </template>
  </AppDialog>
  <AppDialog :open="Boolean(pendingDelete)" alert :label="t('delete')" @update:open="!$event && (pendingDelete = null)">
    <div class="dialog-body">
      <AppText as="h2" variant="heading">{{ t('delete') }}</AppText>
      <AppText>{{ t('deleteItemPrompt', [pendingDelete?.title || '']) }}</AppText>
      <AppFlex class="end">
        <AppButton :disabled="disabled" @click="pendingDelete = null">{{ t('cancel') }}</AppButton>
        <AppButton variant="danger" :disabled="disabled" @click="confirmItemDelete">{{ t('delete') }}</AppButton>
      </AppFlex>
    </div>
  </AppDialog>
</template>

<style>
html,
body,
#app {
  height: 100%;
}

body {
  margin: 0;
  padding: 1rem;
  color: var(--pp-text);
  background: var(--pp-dialog);
  overflow: hidden;
}

.mail-shell {
  height: 100%;
  min-width: 0;
  min-height: 0;
  border: 0;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: .85rem;
}

.mail-header,
.reader-header,
.list-footer,
.dialog-header {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: .55rem;
}

.mail-header,
.banner {
  flex: none;
}

.toolbar-row {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: .55rem;
  min-width: 0;
}

.toolbar-row > :not(.toolbar-search) {
  flex-shrink: 0;
}

.toolbar-search {
  flex: 1 1 12rem;
  min-width: 0;
  margin-top: 0;
  background: var(--pp-input);
}

.end {
  justify-content: flex-end;
}

.account-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: .6rem;
  min-width: 0;
}

.account-title {
  overflow-wrap: anywhere;
}

.banner {
  background: var(--pp-dialog);
}


.notice-banner {
  border-color: color-mix(in srgb, var(--pp-accent) 55%, transparent);
}

.error-banner {
  color: light-dark(#9e241e, #fda4af);
  border-color: color-mix(in srgb, currentColor 35%, transparent);
}

.service-tabs {
  flex: 1 1 0;
  min-height: 0;
  display: flex;
  flex-direction: column;
  gap: .75rem;
}

.service-tabs > [role="tabpanel"] {
  flex: 1 1 0;
  min-height: 0;
}

.service-tabs > [role="tabpanel"]:not([style*="display: none"]) {
  display: flex;
  flex-direction: column;
}

.mail-grid {
  flex: 1 1 0;
  min-height: 0;
  display: grid;
  gap: .85rem;
  grid-template-columns: minmax(10.5rem, 13rem) minmax(16rem, 1.15fr) minmax(18rem, 1.5fr);
  align-items: stretch;
}

.notes-grid {
  flex: 1 1 0;
  min-height: 0;
  display: grid;
  gap: .85rem;
  grid-template-columns: minmax(12rem, 17rem) minmax(18rem, 1fr);
  align-items: stretch;
}

.single-pane {
  flex: 1 1 0;
}

.pane {
  height: 100%;
  min-width: 0;
  min-height: 0;
  padding: .9rem;
  border: 1px solid var(--pp-line);
  border-radius: .8rem;
  background: var(--pp-panel);
  display: flex;
  flex-direction: column;
  gap: .75rem;
  overflow: hidden;
}

.pane-title,
.search-bar,
.list-footer {
  flex: none;
}

.pane-scroll {
  flex: 1 1 0;
  min-height: 0;
  overflow-y: auto;
}

.pane-center {
  display: flex;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 1rem .5rem;
}

.reader-scroll {
  display: flex;
  flex-direction: column;
  gap: .75rem;
  padding-right: .2rem;
}

@media (max-width: 62rem) {
  body {
    overflow: auto;
  }
  .mail-shell {
    height: auto;
    min-height: 100%;
  }
  .mail-grid {
    flex: none;
    grid-template-columns: minmax(10rem, 1fr) minmax(0, 2fr);
    grid-auto-rows: minmax(18rem, 24rem);
  }
  .notes-grid {
    flex: none;
    grid-template-columns: minmax(0, 1fr);
  }
  .reader-pane {
    grid-column: 1 / -1;
    min-height: 22rem;
  }
  .toolbar-row {
    flex-wrap: wrap;
  }
}

@media (max-width: 40rem) {
  .mail-grid {
    grid-template-columns: minmax(0, 1fr);
    grid-auto-rows: auto;
  }
  .pane {
    height: auto;
    max-height: 24rem;
  }
  .reader-pane {
    max-height: 32rem;
  }
}

.mail-list.app-list {
  margin: 0;
  padding-inline-start: 0;
  list-style: none;
  display: flex;
  flex-direction: column;
}

.folder-item.app-button {
  width: 100%;
  justify-content: flex-start;
  text-align: left;
  padding: .48rem .65rem;
  border: 1px solid transparent;
  overflow-wrap: anywhere;
}

.folder-item.app-button:hover {
  background: var(--pp-control);
}

.folder-item.app-button.active {
  background: color-mix(in srgb, var(--pp-accent) 16%, transparent);
  border-color: color-mix(in srgb, var(--pp-accent) 50%, transparent);
  color: var(--pp-accent);
  font-weight: 600;
}

.search-bar {
  display: flex;
  flex-wrap: wrap;
  gap: .45rem;
}

.search-input {
  flex: 1 1 11rem;
  margin-top: 0;
  background: var(--pp-input);
}

.message-row,
.card-row {
  flex: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: .5rem;
  border: 1px solid var(--pp-line);
  border-radius: .6rem;
  background: var(--pp-canvas);
  transition: border-color .15s ease, background-color .15s ease;
}

.message-row {
  padding-right: .35rem;
}

.card-row {
  padding: .75rem .9rem;
}

.card-row-main {
  display: grid;
  gap: .25rem;
  min-width: 0;
}

.message-row:hover {
  border-color: color-mix(in srgb, var(--pp-accent) 45%, transparent);
}

.message-row.selected {
  border-color: var(--pp-accent);
  background: color-mix(in srgb, var(--pp-accent) 12%, var(--pp-canvas));
}

.message-hit.app-button {
  flex: 1;
  min-width: 0;
  text-align: left;
  border: 0;
  background: transparent;
  color: var(--pp-text);
  padding: .6rem .7rem;
  display: grid;
  justify-items: stretch;
  gap: .25rem;
  font-weight: 400;
}

.row-top,
.row-subject {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: .5rem;
  min-width: 0;
}

.sender,
.subject-text {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.message-row.unread .sender,
.message-row.unread .subject-text {
  font-weight: 600;
}

.unread-dot {
  display: inline-block;
  width: .5rem;
  height: .5rem;
  border-radius: 50%;
  background: var(--pp-accent);
  margin-right: .35rem;
  vertical-align: middle;
}

.date {
  font-size: .8rem;
  white-space: nowrap;
}

.star-btn.device-action {
  border: 0;
  background: transparent;
  color: var(--pp-mutedText);
  font-size: 1.05rem;
}

.star-btn.device-action.starred {
  color: var(--pp-accent);
}

.meta-card {
  margin: 0;
  padding: .7rem .85rem;
  border-radius: .6rem;
  background: var(--pp-canvas);
  border: 1px solid var(--pp-line);
  display: grid;
  gap: .3rem;
}

.meta-card > div {
  display: grid;
  grid-template-columns: 4.5rem minmax(0, 1fr);
  gap: .5rem;
}

.meta-card dt {
  color: var(--pp-mutedText);
  font-size: .85rem;
}

.meta-card dd {
  margin: 0;
  overflow-wrap: anywhere;
  font-size: .9rem;
}

.email-body {
  flex: 1 1 auto;
  padding: .85rem;
  border-radius: .6rem;
  background: var(--pp-canvas);
  border: 1px solid var(--pp-line);
  min-height: 8rem;
}

.plain-body {
  margin: 0;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font-family: inherit;
  line-height: 1.5;
}

.html-body {
  overflow-wrap: anywhere;
  line-height: 1.5;
}

.html-body a {
  color: var(--pp-accent);
}

dialog.app-dialog {
  width: min(32rem, calc(100% - 2rem));
  border: 1px solid var(--pp-line);
  border-radius: .8rem;
  background: var(--pp-dialog);
  color: var(--pp-text);
  padding: 1rem;
}

dialog.app-dialog.compose-dialog {
  width: min(44rem, calc(100% - 2rem));
}

dialog.app-dialog::backdrop {
  background: color-mix(in srgb, var(--pp-canvas) 65%, transparent);
}

.dialog-body {
  display: grid;
  gap: .75rem;
}

label {
  display: grid;
  gap: .3rem;
}

.dialog-input {
  background: var(--pp-input);
  margin-top: 0;
}

.compose-textarea {
  resize: vertical;
  min-height: 10rem;
  font-family: inherit;
}

.note-body-label {
  flex: 1 1 0;
  display: flex;
  flex-direction: column;
}

.note-textarea {
  flex: 1 1 0;
  min-height: 14rem;
  resize: none;
  font-family: inherit;
}

.inline-check {
  display: flex;
  align-items: center;
  gap: .5rem;
  cursor: pointer;
}

[data-density="compact"] .pane {
  padding: .65rem;
}
</style>
