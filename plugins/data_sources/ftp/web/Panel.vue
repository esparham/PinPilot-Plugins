<script setup>
import { computed, reactive, ref, watch } from 'vue'

const {
  AppAlert,
  AppBadge,
  AppBreadcrumb,
  AppButton,
  AppCard,
  AppDataGrid,
  AppDialog,
  AppEmptyState,
  AppFileInput,
  AppFlex,
  AppInput,
  AppMedia,
  AppSelect,
  AppStat,
  AppTabs,
  AppText,
  AppTextarea,
  AppToast,
  useSourcePanel,
} = window.PinPilotUI

const panel = useSourcePanel()
const { t } = panel

const currentPath = ref('/')
const pathInput = ref('/')
const searchQuery = ref('')
const entries = ref([])
const initialized = ref(false)

const selectedFile = ref(null)
const decodeMode = ref('auto')
const fileViewTab = ref('preview')
const fileText = ref('')
const fileBase64 = ref('')
const fileSize = ref(0)
const editBuffer = ref('')
const statusMessage = ref('')

const newFolderOpen = ref(false)
const newFolderPath = ref('')

const uploadOpen = ref(false)
const uploadForm = reactive({ path: '', contents: '' })

const renameOpen = ref(false)
const renameForm = reactive({ fromPath: '', toPath: '' })

const deleteOpen = ref(false)
const deleteTarget = ref(null)

const downloadOpen = ref(false)
const downloadForm = reactive({ remotePath: '', localPath: '' })

const IMAGE_MIMES = {
  png: 'image/png',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  gif: 'image/gif',
  webp: 'image/webp',
  svg: 'image/svg+xml',
  bmp: 'image/bmp',
  ico: 'image/x-icon',
}
const AUDIO_MIMES = {
  mp3: 'audio/mpeg',
  wav: 'audio/wav',
  ogg: 'audio/ogg',
  flac: 'audio/flac',
  m4a: 'audio/mp4',
  aac: 'audio/aac',
}
const VIDEO_MIMES = {
  mp4: 'video/mp4',
  webm: 'video/webm',
  mov: 'video/quicktime',
  m4v: 'video/mp4',
}
const OTHER_BINARY_EXTS = new Set(['pdf', 'zip', 'gz', 'tar', '7z', 'rar', 'exe', 'bin', 'dll', 'so', 'dmg', 'iso', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx'])

function fileExtension(path) {
  const name = (path || '').split('/').pop() || ''
  const idx = name.lastIndexOf('.')
  return idx > 0 ? name.slice(idx + 1).toLowerCase() : ''
}

function detectPreviewKind(path, mode = decodeMode.value) {
  if (mode === 'text') return 'text'
  if (mode === 'json') return 'json'
  const ext = fileExtension(path)
  if (mode === 'base64') {
    if (IMAGE_MIMES[ext]) return 'image'
    if (AUDIO_MIMES[ext]) return 'audio'
    if (VIDEO_MIMES[ext]) return 'video'
    return 'binary'
  }
  if (IMAGE_MIMES[ext]) return 'image'
  if (AUDIO_MIMES[ext]) return 'audio'
  if (VIDEO_MIMES[ext]) return 'video'
  if (OTHER_BINARY_EXTS.has(ext)) return 'binary'
  if (ext === 'csv' || ext === 'tsv') return 'csv'
  if (ext === 'json') return 'json'
  return 'text'
}

const previewKind = computed(() => detectPreviewKind(selectedFile.value))
const isBinaryPreview = computed(() => ['image', 'audio', 'video', 'binary'].includes(previewKind.value))

const mediaMime = computed(() => {
  const ext = fileExtension(selectedFile.value)
  return IMAGE_MIMES[ext] || AUDIO_MIMES[ext] || VIDEO_MIMES[ext] || 'application/octet-stream'
})

const mediaDataUrl = computed(() => {
  if (!fileBase64.value || !['image', 'audio', 'video'].includes(previewKind.value)) return ''
  return `data:${mediaMime.value};base64,${fileBase64.value}`
})

function parseDelimited(text, delimiter) {
  const lines = text.split(/\r?\n/).filter(line => line.trim().length > 0)
  if (!lines.length) return { columns: [], rows: [] }
  const splitLine = line => {
    const cells = []
    let current = ''
    let inQuotes = false
    for (let i = 0; i < line.length; i += 1) {
      const ch = line[i]
      if (ch === '"') {
        if (inQuotes && line[i + 1] === '"') {
          current += '"'
          i += 1
        } else {
          inQuotes = !inQuotes
        }
      } else if (ch === delimiter && !inQuotes) {
        cells.push(current)
        current = ''
      } else {
        current += ch
      }
    }
    cells.push(current)
    return cells
  }
  const headers = splitLine(lines[0])
  const columns = headers.map((header, idx) => ({
    key: `c${idx}`,
    label: header || `Col ${idx + 1}`,
    sortable: true,
  }))
  const rows = lines.slice(1, 201).map((line, rowIdx) => {
    const values = splitLine(line)
    const cells = {}
    columns.forEach((col, colIdx) => {
      cells[col.key] = values[colIdx] ?? ''
    })
    return { id: String(rowIdx), cells }
  })
  return { columns, rows }
}

const csvData = computed(() => {
  if (previewKind.value !== 'csv' || !fileText.value) return { columns: [], rows: [] }
  const delimiter = fileExtension(selectedFile.value) === 'tsv' ? '\t' : ','
  return parseDelimited(fileText.value, delimiter)
})

const targetLabel = computed(() => {
  const user = panel.options.username || 'anonymous'
  const host = panel.options.host || '—'
  const port = panel.options.port ?? 21
  return `${user}@${host}:${port}`
})

const securityLabel = computed(() => {
  const mode = panel.options.security || 'ftps_explicit'
  if (mode === 'ftps_implicit') return 'FTPS (Implicit)'
  if (mode === 'ftp') return 'FTP (Plain)'
  return 'FTPS (Explicit)'
})

const breadcrumbs = computed(() => {
  const clean = (currentPath.value || '/').replace(/\/+$/, '') || '/'
  const parts = clean === '/' ? [] : clean.split('/').filter(Boolean)
  const crumbs = [{ label: '/', path: '/' }]
  let acc = ''
  for (const part of parts) {
    acc += '/' + part
    crumbs.push({ label: part, path: acc })
  }
  return crumbs
})

const canGoUp = computed(() => (currentPath.value || '/') !== '/')

const columns = computed(() => [
  { key: 'name', label: t('name'), sortable: true },
  { key: 'type', label: t('type'), sortable: true },
  { key: 'size', label: t('size'), sortable: true },
  { key: 'modified', label: t('modified'), sortable: true },
  { key: 'actions', label: t('actions') },
])

const filteredRows = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  const list = q
    ? entries.value.filter(entry => (entry.name || '').toLowerCase().includes(q))
    : entries.value
  return list.map(entry => ({
    id: entry.path,
    entry,
    cells: {
      name: entry.name,
      type: entry.type,
      size: entry.size ?? -1,
      modified: entry.modified || '—',
      actions: entry.path,
    },
  }))
})

const viewerTabs = computed(() => {
  const tabs = [{ value: 'preview', label: t('previewTab') }]
  if (!isBinaryPreview.value) tabs.push({ value: 'edit', label: t('editTab') })
  return tabs
})

const decodeOptions = computed(() => [
  { value: 'auto', label: t('decodeAuto') },
  { value: 'text', label: t('decodeText') },
  { value: 'json', label: t('decodeJson') },
  { value: 'base64', label: t('decodeBase64') },
])

function joinPath(base, name) {
  const cleanBase = (base || '/').replace(/\/+$/, '') || '/'
  const cleanName = (name || '').replace(/^\/+/, '')
  return cleanBase === '/' ? `/${cleanName}` : `${cleanBase}/${cleanName}`
}

function parentPath(path) {
  const clean = (path || '/').replace(/\/+$/, '') || '/'
  if (clean === '/') return '/'
  const idx = clean.lastIndexOf('/')
  return idx <= 0 ? '/' : clean.slice(0, idx)
}

function formatSize(bytes) {
  if (bytes == null || bytes < 0) return '—'
  if (bytes < 1024) return t('bytes', [bytes])
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

async function testConnection() {
  const res = await panel.run('test_connection', {})
  if (res?.path && !initialized.value) {
    initialized.value = true
    await loadDirectory(res.path)
  }
}

async function loadDirectory(path = currentPath.value) {
  const res = await panel.run('list_directory', { path })
  if (res?.ok) {
    currentPath.value = res.path || '/'
    pathInput.value = currentPath.value
    entries.value = Array.isArray(res.entries) ? res.entries : []
  }
}

async function openEntry(entry) {
  if (entry.type === 'dir') {
    await loadDirectory(entry.path)
    return
  }
  decodeMode.value = 'auto'
  await readFile(entry.path)
}

async function readFile(path) {
  const kind = detectPreviewKind(path)
  const requestDecode = ['image', 'audio', 'video', 'binary'].includes(kind)
    ? 'base64'
    : kind === 'json'
      ? 'json'
      : 'text'
  const res = await panel.run('read_file', { path, decode: requestDecode })
  if (res?.ok) {
    selectedFile.value = res.path || path
    fileSize.value = res.size ?? 0
    if (requestDecode === 'base64') {
      fileBase64.value = typeof res.contents === 'string' ? res.contents : ''
      fileText.value = ''
      editBuffer.value = ''
      fileViewTab.value = 'preview'
    } else {
      fileBase64.value = ''
      const formatted = typeof res.contents === 'string'
        ? res.contents
        : JSON.stringify(res.contents, null, 2)
      fileText.value = formatted
      editBuffer.value = formatted
    }
  }
}

async function saveEditedFile() {
  if (!selectedFile.value) return
  const res = await panel.run('write_file', {
    path: selectedFile.value,
    contents: editBuffer.value,
    encoding: 'utf-8',
  })
  if (res?.ok) {
    fileText.value = editBuffer.value
    fileSize.value = res.size ?? editBuffer.value.length
    await loadDirectory(currentPath.value)
  }
}

function openDownloadDialog(remotePath) {
  const filename = (remotePath || '').split('/').pop() || 'download'
  const defaultDir = (panel.options.download_dir || '').trim() || '/tmp'
  downloadForm.remotePath = remotePath
  downloadForm.localPath = joinPath(defaultDir, filename)
  downloadOpen.value = true
}

async function submitHostDownload() {
  const remotePath = downloadForm.remotePath.trim()
  const localPath = downloadForm.localPath.trim()
  if (!remotePath || !localPath) return
  const res = await panel.run('download_file', {
    remote_path: remotePath,
    local_path: localPath,
    overwrite: true,
  })
  if (res?.ok) {
    downloadOpen.value = false
    statusMessage.value = t('savedTo', [res.local_path || localPath])
  }
}

async function downloadToBrowser() {
  const remotePath = downloadForm.remotePath.trim()
  if (!remotePath) return
  const res = await panel.run('read_file', { path: remotePath, decode: 'base64' })
  if (!res?.ok || typeof res.contents !== 'string') return
  const binary = atob(res.contents)
  const bytes = new Uint8Array(binary.length)
  for (let i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i)
  const blob = new Blob([bytes])
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = remotePath.split('/').pop() || 'download'
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
  downloadOpen.value = false
}

function openNewFolder() {
  newFolderPath.value = joinPath(currentPath.value, 'new-folder')
  newFolderOpen.value = true
}

async function submitNewFolder() {
  const target = newFolderPath.value.trim()
  if (!target) return
  const res = await panel.run('make_directory', { path: target })
  if (res?.ok) {
    newFolderOpen.value = false
    await loadDirectory(currentPath.value)
  }
}

function openUploadDialog() {
  uploadForm.path = joinPath(currentPath.value, 'example.txt')
  uploadForm.contents = ''
  uploadOpen.value = true
}

function onLocalFiles(files) {
  const file = files?.[0]
  if (!file) return
  uploadForm.path = joinPath(currentPath.value, file.name)
  const reader = new FileReader()
  reader.onload = () => {
    uploadForm.contents = typeof reader.result === 'string' ? reader.result : ''
  }
  reader.readAsText(file)
}

async function submitUpload() {
  const target = uploadForm.path.trim()
  if (!target) return
  const res = await panel.run('write_file', {
    path: target,
    contents: uploadForm.contents,
    encoding: 'utf-8',
  })
  if (res?.ok) {
    uploadOpen.value = false
    await loadDirectory(currentPath.value)
    decodeMode.value = 'auto'
    await readFile(res.path || target)
  }
}

function openRename(entry) {
  renameForm.fromPath = entry.path
  renameForm.toPath = entry.path
  renameOpen.value = true
}

async function submitRename() {
  const fromPath = renameForm.fromPath.trim()
  const toPath = renameForm.toPath.trim()
  if (!fromPath || !toPath || fromPath === toPath) return
  const res = await panel.run('rename', { from_path: fromPath, to_path: toPath })
  if (res?.ok) {
    renameOpen.value = false
    if (selectedFile.value === fromPath) selectedFile.value = toPath
    await loadDirectory(currentPath.value)
  }
}

function confirmDelete(entry) {
  deleteTarget.value = entry
  deleteOpen.value = true
}

async function executeDelete() {
  const entry = deleteTarget.value
  if (!entry) return
  const action = entry.type === 'dir' ? 'delete_directory' : 'delete_file'
  const res = await panel.run(action, { path: entry.path })
  if (res?.ok) {
    deleteOpen.value = false
    if (selectedFile.value === entry.path) {
      selectedFile.value = null
      fileText.value = ''
      fileBase64.value = ''
      editBuffer.value = ''
    }
    await loadDirectory(currentPath.value)
  }
}

watch(
  () => panel.ready,
  ready => {
    if (ready && !initialized.value) {
      initialized.value = true
      const base = panel.options.base_path || '/'
      currentPath.value = base
      pathInput.value = base
      loadDirectory(base)
    }
  },
  { immediate: true },
)
</script>

<template>
  <main class="source-workspace" :aria-busy="panel.busy">
    <header class="source-header">
      <div>
        <AppText as="h1" variant="heading">{{ t('title') }}</AppText>
        <AppText variant="muted">{{ t('subtitle') }}</AppText>
      </div>
      <AppBadge
        :tone="!panel.available ? 'danger' : 'neutral'"
        :label="t(!panel.ready || panel.busy ? 'working' : panel.available ? 'ready' : 'unavailable')"
      />
    </header>

    <AppAlert
      v-if="panel.error || panel.sourceError"
      :key="panel.error || panel.sourceError"
      urgent
      :message="panel.error || panel.sourceError"
      :dismiss-label="t('dismiss')"
      @dismiss="panel.dismissError()"
    />
    <AppAlert v-else-if="!panel.available" urgent :message="t('offlineNotice')" />
    <AppToast
      v-if="(panel.completed || statusMessage) && !panel.error && !panel.sourceError"
      :message="statusMessage || t('success')"
      :duration="3500"
      @dismiss="panel.completed = false; statusMessage = ''"
    />

    <AppCard>
      <div class="source-actions">
        <div class="source-grid ftp-stats">
          <AppStat :label="t('target')" :value="targetLabel" :detail="securityLabel" />
          <AppStat
            :label="t('mode')"
            :value="panel.options.passive === false ? t('active') : t('passive')"
            :detail="`${t('basePath')}: ${panel.options.base_path || '/'}`"
          />
        </div>
        <AppFlex class="ftp-toolbar-actions">
          <AppButton :disabled="panel.disabled" @click="testConnection">{{ t('test') }}</AppButton>
          <AppButton variant="primary" :disabled="panel.disabled" @click="loadDirectory(currentPath)">{{ t('refresh') }}</AppButton>
        </AppFlex>
      </div>
    </AppCard>

    <div class="source-stack">
      <AppCard :title="t('browser')">
        <div class="source-stack">
          <div class="ftp-nav-row">
            <AppBreadcrumb :label="t('path')">
              <ol class="ftp-crumbs">
                <li v-for="(crumb, index) in breadcrumbs" :key="crumb.path">
                  <AppButton
                    variant="ghost"
                    :disabled="panel.disabled || index === breadcrumbs.length - 1"
                    @click="loadDirectory(crumb.path)"
                  >
                    {{ crumb.label }}
                  </AppButton>
                </li>
              </ol>
            </AppBreadcrumb>
          </div>

          <div class="ftp-controls-row">
            <form class="ftp-path-bar" @submit.prevent="loadDirectory(pathInput)">
              <AppInput v-model="pathInput" :label="t('path')" placeholder="/" />
              <AppButton type="submit" :disabled="panel.disabled">{{ t('go') }}</AppButton>
              <AppButton :disabled="panel.disabled || !canGoUp" @click="loadDirectory(parentPath(currentPath))">{{ t('up') }}</AppButton>
            </form>

            <div class="ftp-filter-bar">
              <div class="ftp-filter">
                <AppInput v-model="searchQuery" :label="t('filter')" placeholder="…" />
              </div>
              <AppFlex class="ftp-toolbar-actions">
                <AppButton :disabled="panel.disabled" @click="openNewFolder">{{ t('newFolder') }}</AppButton>
                <AppButton variant="primary" :disabled="panel.disabled" @click="openUploadDialog">{{ t('newFile') }}</AppButton>
              </AppFlex>
            </div>
          </div>

          <AppDataGrid
            :label="t('browser')"
            :columns="columns"
            :rows="filteredRows"
            :empty-text="t('emptyDir')"
          >
            <template #name="{ row }">
              <AppButton variant="ghost" :disabled="panel.disabled" @click="openEntry(row.entry)">
                {{ row.entry.type === 'dir' ? `📁 ${row.entry.name}` : `📄 ${row.entry.name}` }}
              </AppButton>
            </template>
            <template #type="{ value }">
              <AppBadge :tone="value === 'dir' ? 'accent' : 'neutral'" :label="t(value || 'unknown')" />
            </template>
            <template #size="{ value }">
              <span class="source-number">{{ formatSize(value) }}</span>
            </template>
            <template #modified="{ value }">
              <span class="ftp-nowrap">{{ value }}</span>
            </template>
            <template #actions="{ row }">
              <AppFlex class="ftp-row-actions">
                <AppButton
                  v-if="row.entry.type !== 'dir'"
                  variant="ghost"
                  :disabled="panel.disabled"
                  @click="openDownloadDialog(row.entry.path)"
                >
                  {{ t('download') }}
                </AppButton>
                <AppButton variant="ghost" :disabled="panel.disabled" @click="openRename(row.entry)">{{ t('rename') }}</AppButton>
                <AppButton variant="danger" :disabled="panel.disabled" @click="confirmDelete(row.entry)">{{ t('delete') }}</AppButton>
              </AppFlex>
            </template>
          </AppDataGrid>
        </div>
      </AppCard>

      <AppCard :title="t('viewer')">
        <AppEmptyState v-if="!selectedFile" :description="t('noFileSelected')" />
        <div v-else class="source-stack">
          <div class="source-actions">
            <AppStat :label="t('fileName')" :value="selectedFile" :detail="formatSize(fileSize)" />
            <AppFlex class="ftp-toolbar-actions">
              <div class="ftp-decode">
                <AppSelect v-model="decodeMode" :label="t('decodeMode')" :options="decodeOptions" @update:model-value="readFile(selectedFile)" />
              </div>
              <AppButton variant="primary" :disabled="panel.disabled" @click="openDownloadDialog(selectedFile)">{{ t('download') }}</AppButton>
            </AppFlex>
          </div>

          <AppTabs v-model="fileViewTab" :label="t('viewer')" :tabs="viewerTabs">
            <template #preview>
              <div v-if="previewKind === 'image'" class="ftp-media-wrap">
                <AppMedia kind="image" :src="mediaDataUrl" :alt="selectedFile" />
              </div>
              <div v-else-if="previewKind === 'audio'" class="ftp-media-wrap">
                <AppMedia kind="audio" :src="mediaDataUrl" :label="selectedFile" />
              </div>
              <div v-else-if="previewKind === 'video'" class="ftp-media-wrap">
                <AppMedia kind="video" :src="mediaDataUrl" :label="selectedFile" />
              </div>
              <div v-else-if="previewKind === 'binary'" class="ftp-binary-box">
                <AppEmptyState :description="t('binaryPreviewNotice', [fileExtension(selectedFile).toUpperCase() || 'BIN'])">
                  <template #actions>
                    <AppButton variant="primary" :disabled="panel.disabled" @click="openDownloadDialog(selectedFile)">{{ t('download') }}</AppButton>
                  </template>
                </AppEmptyState>
              </div>
              <AppDataGrid
                v-else-if="previewKind === 'csv'"
                :label="selectedFile"
                :columns="csvData.columns"
                :rows="csvData.rows"
                :empty-text="t('emptyDir')"
              />
              <pre v-else class="source-output" tabindex="0">{{ fileText }}</pre>
            </template>
            <template v-if="!isBinaryPreview" #edit>
              <div class="source-stack">
                <AppTextarea v-model="editBuffer" :label="t('fileContents')" rows="12" spellcheck="false" />
                <div class="source-actions">
                  <AppButton variant="primary" :disabled="panel.disabled" @click="saveEditedFile">{{ t('saveFile') }}</AppButton>
                </div>
              </div>
            </template>
          </AppTabs>
        </div>
      </AppCard>
    </div>

    <AppDialog v-model:open="downloadOpen" :label="t('downloadTitle')" dismiss-on-backdrop>
      <form class="source-stack ftp-dialog" @submit.prevent="submitHostDownload">
        <AppText as="h2" variant="heading">{{ t('downloadTitle') }}</AppText>
        <AppInput v-model="downloadForm.remotePath" :label="t('fileName')" disabled />
        <AppInput v-model="downloadForm.localPath" :label="t('hostPath')" required autofocus />
        <AppText variant="muted">{{ t('hostPathHint') }}</AppText>
        <div class="source-actions">
          <AppButton @click="downloadOpen = false">{{ t('cancel') }}</AppButton>
          <AppFlex class="ftp-toolbar-actions">
            <AppButton :disabled="panel.disabled" @click="downloadToBrowser">{{ t('downloadToBrowser') }}</AppButton>
            <AppButton type="submit" variant="primary" :disabled="panel.disabled">{{ t('downloadToHost') }}</AppButton>
          </AppFlex>
        </div>
      </form>
    </AppDialog>

    <AppDialog v-model:open="newFolderOpen" :label="t('newFolder')" dismiss-on-backdrop>
      <form class="source-stack ftp-dialog" @submit.prevent="submitNewFolder">
        <AppText as="h2" variant="heading">{{ t('newFolder') }}</AppText>
        <AppInput v-model="newFolderPath" :label="t('folderPath')" required autofocus />
        <div class="source-actions">
          <AppButton @click="newFolderOpen = false">{{ t('cancel') }}</AppButton>
          <AppButton type="submit" variant="primary" :disabled="panel.disabled">{{ t('confirm') }}</AppButton>
        </div>
      </form>
    </AppDialog>

    <AppDialog v-model:open="uploadOpen" :label="t('newFile')" dismiss-on-backdrop>
      <form class="source-stack ftp-dialog" @submit.prevent="submitUpload">
        <AppText as="h2" variant="heading">{{ t('newFile') }}</AppText>
        <AppInput v-model="uploadForm.path" :label="t('fileName')" required autofocus />
        <label class="source-field">
          <AppText variant="label">{{ t('uploadLocal') }}</AppText>
          <AppFileInput @files="onLocalFiles" />
        </label>
        <AppTextarea v-model="uploadForm.contents" :label="t('fileContents')" rows="8" spellcheck="false" />
        <div class="source-actions">
          <AppButton @click="uploadOpen = false">{{ t('cancel') }}</AppButton>
          <AppButton type="submit" variant="primary" :disabled="panel.disabled">{{ t('saveFile') }}</AppButton>
        </div>
      </form>
    </AppDialog>

    <AppDialog v-model:open="renameOpen" :label="t('rename')" dismiss-on-backdrop>
      <form class="source-stack ftp-dialog" @submit.prevent="submitRename">
        <AppText as="h2" variant="heading">{{ t('rename') }}</AppText>
        <AppInput v-model="renameForm.fromPath" :label="t('fromPath')" disabled />
        <AppInput v-model="renameForm.toPath" :label="t('toPath')" required autofocus />
        <div class="source-actions">
          <AppButton @click="renameOpen = false">{{ t('cancel') }}</AppButton>
          <AppButton type="submit" variant="primary" :disabled="panel.disabled">{{ t('confirm') }}</AppButton>
        </div>
      </form>
    </AppDialog>

    <AppDialog v-model:open="deleteOpen" alert :label="t('deleteTitle')" dismiss-on-backdrop>
      <div class="source-stack ftp-dialog">
        <AppText as="h2" variant="heading">{{ t('deleteTitle') }}</AppText>
        <AppText>{{ t('deletePrompt', [deleteTarget?.path || '']) }}</AppText>
        <div class="source-actions">
          <AppButton @click="deleteOpen = false">{{ t('cancel') }}</AppButton>
          <AppButton variant="danger" :disabled="panel.disabled" @click="executeDelete">{{ t('delete') }}</AppButton>
        </div>
      </div>
    </AppDialog>
  </main>
</template>

<style>
.ftp-stats { flex: 1 1 24rem; }
.ftp-toolbar-actions { display: flex; flex-wrap: wrap; gap: .5rem; align-items: center; }
.ftp-row-actions { display: flex; flex-wrap: nowrap; gap: .4rem; align-items: center; white-space: nowrap; }
.ftp-nowrap { white-space: nowrap; }
.ftp-crumbs { display: flex; flex-wrap: wrap; gap: .25rem; list-style: none; padding: 0; margin: 0; align-items: center; }
.ftp-crumbs li:not(:last-child)::after { content: "/"; margin-left: .25rem; color: var(--pp-mutedText); }
.ftp-controls-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 24rem), 1fr)); gap: .85rem; align-items: end; }
.ftp-path-bar { display: flex; flex-wrap: nowrap; gap: .5rem; align-items: end; }
.ftp-path-bar > :first-child { flex: 1 1 auto; min-width: 10rem; }
.ftp-path-bar > button { flex-shrink: 0; }
.ftp-filter-bar { display: flex; flex-wrap: wrap; gap: .5rem; align-items: end; justify-content: space-between; }
.ftp-filter { flex: 1 1 12rem; }
.ftp-decode { min-width: 10rem; }
.ftp-media-wrap { display: flex; justify-content: center; padding: .5rem; background: var(--pp-input); border: 1px solid var(--pp-line); border-radius: .55rem; }
.ftp-media-wrap img, .ftp-media-wrap video { max-width: 100%; max-height: 32rem; object-fit: contain; border-radius: .35rem; }
.ftp-media-wrap audio { width: 100%; }
.ftp-dialog { min-width: min(92vw, 32rem); padding: .25rem; }
</style>
