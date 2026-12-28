import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('HTTP uses the saved request and shows the response body', async ({ open, lastRequest }) => {
  const { page, frame } = await open({ options: { method: 'POST', url: 'http://127.0.0.1/example' }, replies: { request: { status_code: 201, response_body: { created: true } } } })
  await frame.getByRole('button', { name: 'Send request' }).click()
  await frame.getByText('201', { exact: true }).waitFor()
  assert.deepEqual((await lastRequest(page)).parameters, {})
  assert.match(await frame.locator('pre').innerText(), /"created": true/)
  await frame.getByRole('button', { name: 'Request overrides (optional)', exact: true }).click()
  await frame.getByLabel('Headers (JSON)', { exact: true }).fill('[]')
  await frame.getByRole('button', { name: 'Send request' }).click()
  await frame.getByRole('alert').getByText('Query parameters and headers must be JSON objects.').waitFor()
  assert.equal(await page.evaluate(() => requests.length), 1)
  await frame.getByLabel('Headers (JSON)', { exact: true }).fill('{"X-Test":"yes"}')
  await frame.getByLabel('Request body (optional)', { exact: true }).fill('false')
  await frame.getByRole('button', { name: 'Send request' }).click()
  await page.waitForFunction(() => requests.length === 2)
  assert.deepEqual((await lastRequest(page)).parameters, { headers: { 'X-Test': 'yes' }, body: false })
  await page.close()
})
