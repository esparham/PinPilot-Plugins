import assert from 'node:assert/strict'
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import { test } from 'node:test'
import { pathToFileURL } from 'node:url'

const { chromium } = await import(process.env.PINPILOT_PLAYWRIGHT_MODULE ||
  new URL('../node_modules/playwright/index.mjs', import.meta.url))
const source = pathToFileURL(process.argv[2] + '/')
const host = pathToFileURL(process.argv[3] + '/')
const name = source.pathname.split('/').at(-2)
const manifest = JSON.parse(await readFile(new URL('plugin.json', source)))
const assets = `/plugin-ui/v1/panels/${manifest.plugin_id}/`
const publicRoot = new URL('frontend/public/', host)
const policy = (await readFile(new URL('backend/api/plugins.py', host), 'utf8')).match(/"Content-Security-Policy": "([^"]+)"/)[1]
const server = createServer(async (req, res) => {
  try {
    const path = new URL(req.url, 'http://localhost').pathname
    if (path === '/') {
      res.writeHead(200, { 'Content-Type': 'text/html' }).end('<!doctype html><html><body style="margin:0"><iframe title="Source" sandbox="allow-scripts" style="border:0;width:100%;height:100vh"></iframe></body></html>')
      return
    }
    const panel = /^\/panels\/([a-z_]+)\/(index(?:\.panel)?\.(?:html|css|js))$/.exec(path)
    const bundledAsset = path.startsWith(assets) && /^index\.panel\.(?:css|js)$/.test(path.slice(assets.length))
    if (panel && panel[1] !== name) { res.writeHead(404).end(); return }
    const localAsset = panel || bundledAsset
    const file = localAsset
      ? new URL('web/' + (panel?.[2] || path.slice(assets.length)), source)
      : new URL('.' + path, publicRoot)
    if (!file.href.startsWith(localAsset ? source.href : publicRoot.href)) { res.writeHead(403).end(); return }
    const content = await readFile(file)
    const type = file.pathname.endsWith('.css') ? 'text/css' : file.pathname.endsWith('.js') ? 'text/javascript' : 'text/html'
    res.writeHead(200, { 'Content-Type': type, ...(panel ? { 'Content-Security-Policy': policy } : {}) }).end(content)
  } catch { res.writeHead(404).end() }
})
await new Promise(resolve => server.listen(0, '127.0.0.1', resolve))
let browser
const base = `http://127.0.0.1:${server.address().port}`
const errors = []

async function open({ options = {}, ports = {}, replies = {}, autoReply = true } = {}) {
  const page = await browser.newPage({ viewport: { width: 1100, height: 900 } })
  page.setDefaultTimeout(5000)
  page.on('pageerror', error => errors.push(`${name}: ${error.message}`))
  await page.goto(base)
  const translations = Object.fromEntries(await Promise.all(['en', 'de'].map(async locale => [locale,
    JSON.parse(await readFile(new URL(`locales/${locale}.json`, source))),
  ])))
  await page.evaluate(({ name, options, ports, replies, autoReply, translations }) => {
    window.requests = []
    window.autoReply = autoReply
    const frame = document.querySelector('iframe')
    window.send = body => frame.contentWindow.postMessage({ ...body, protocol: 2 }, '*')
    window.addEventListener('message', event => {
      const message = event.data
      if (event.source !== frame.contentWindow || message?.protocol !== 2) return
      requests.push(message)
      if (window.autoReply && message.type === 'action') {
        send({ type: 'actionResult', id: message.id, result: replies[message.action] ?? {} })
      }
    })
    frame.onload = () => {
      send({ type: 'init', locale: 'en', translations, options, theme: { colorScheme: 'dark' } })
      send({ type: 'state', state: { available: true, ports } })
    }
    frame.src = '/panels/' + name + '/index.html'
  }, { name, options, ports, replies, autoReply, translations })
  const frame = page.frameLocator('iframe')
  await frame.getByRole('heading', { level: 1 }).waitFor()
  return { page, frame }
}
const lastRequest = page => page.evaluate(() => requests.at(-1))
const send = (page, message) => page.evaluate(message => send(message), message)

export async function testPanel(title, behavior = async () => {}) {
  try {
    browser = await chromium.launch({ headless: true, args: ['--no-sandbox'] })
    await test('panel supports both locales and narrow viewports', async () => {
      assert.equal(manifest.devices[0].panels.source, 'index.html')
      const labels = Object.fromEntries(await Promise.all(['en', 'de'].map(async locale => [locale,
        JSON.parse(await readFile(new URL(`locales/${locale}.json`, source))),
      ])))
      assert.deepEqual(Object.keys(labels.en).sort(), Object.keys(labels.de).sort(), name)
      const { page, frame } = await open({
        options: { storage_key: 'test-records', email_address: 'test@example.com' },
        replies: { collections: { collections: [] }, list_backups: { backups: [] }, list_folders: { folders: [] }, list_messages: { messages: [] } },
      })
      await frame.locator('fieldset[disabled]').waitFor({ state: 'detached' })
      for (const locale of ['de', 'en']) {
        await send(page, { type: 'locale', locale })
        await frame.locator(`html[lang="${locale}"]`).waitFor()
        assert(await frame.getByRole('heading', { level: 1 }).innerText())
      }
      await send(page, { type: 'theme', theme: { colorScheme: 'light', colors: { text: '#172e41', dialog: '#ffffff', panel: '#f5f7fa', control: '#ffffff', input: '#ffffff', mutedText: '#64748b', canvas: '#f1f5f9', accent: '#059669', accentText: '#ffffff' } } })
      const screenshots = process.env.PINPILOT_SOURCE_SCREENSHOTS
      if (screenshots) await page.screenshot({ path: `${screenshots}/${name}-desktop.png`, fullPage: true })
      await page.setViewportSize({ width: 360, height: 800 })
      assert(await frame.locator('body').evaluate(el => el.scrollWidth <= innerWidth + 1), name + ' overflows on mobile')
      if (screenshots) await page.screenshot({ path: `${screenshots}/${name}.png`, fullPage: true })
      await page.close()
    })
    if (title) await test(title, () => behavior({ open, lastRequest, send }))
    assert.deepEqual(errors, [])
  } finally {
    await browser?.close()
    await new Promise(resolve => server.close(resolve))
  }
}

export function testReadPanel(initial, reply, after, expected) {
  return testPanel('read actions, correlated replies, error recovery, and live readings', async ({ open, send, lastRequest }) => {
    const { page, frame } = await open({ ports: initial, autoReply: false })
    const body = frame.locator('body')
    const button = frame.getByRole('button', { name: 'Read now' })
    await body.evaluate(async () => { await document.fonts.ready })
    const position = await button.boundingBox()

    const read = async (afterId = 0) => {
      await button.click()
      const message = await page.waitForFunction(id =>
        requests.find(request => request.type === 'action' && request.id > id), afterId)
      try {
        const request = await message.jsonValue()
        assert.equal(request.action, 'read')
        return request.id
      } finally {
        await message.dispose()
      }
    }

    const firstId = await read()
    assert.equal(await button.isDisabled(), true)
    const unrelatedId = firstId + 10
    await body.evaluate((element, id) => {
      function received(event) {
        if (event.source !== parent || event.data?.type !== 'actionResult' || event.data.id !== id) return
        window.removeEventListener('message', received)
        element.dataset.testReplyReceived = String(id)
      }
      window.addEventListener('message', received)
    }, unrelatedId)
    await send(page, { type: 'actionResult', id: unrelatedId, result: reply })
    await frame.locator(`body[data-test-reply-received="${unrelatedId}"]`).waitFor({ state: 'attached' })
    assert.equal(await button.isDisabled(), true)
    await send(page, { type: 'error', id: firstId, message: 'Temporary read failure' })
    await frame.getByRole('alert').getByText('Temporary read failure').waitFor()
    const retryId = await read(firstId)
    await send(page, { type: 'actionResult', id: retryId, result: reply })
    await frame.getByText('Action completed.', { exact: true }).waitFor()
    assert.equal(Math.round((await button.boundingBox()).y), Math.round(position.y), 'Feedback must not move controls')
    await send(page, { type: 'state', state: { available: true, ports: after } })
    await frame.getByText(expected, { exact: true }).waitFor()
    await page.close()
  })
}
