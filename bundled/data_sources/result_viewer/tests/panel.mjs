import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('result viewer preserves null, false, plain text, and incoming workflow values', async ({ open, lastRequest, send }) => {
  const { page, frame } = await open({ ports: { value: null } })
  await frame.locator('pre').getByText('null', { exact: true }).waitFor()
  await frame.getByLabel('Value', { exact: true }).fill('false')
  await frame.getByRole('button', { name: 'Publish value' }).click()
  await frame.getByText('Action completed.', { exact: true }).waitFor()
  assert.equal((await lastRequest(page)).parameters.value, false)
  await send(page, { type: 'state', state: { ports: { value: { workflow: 123 } } } })
  await frame.locator('pre').getByText(/workflow/).waitFor()
  await frame.getByRole('combobox').click()
  await frame.getByRole('option', { name: 'Text', exact: true }).click()
  await frame.getByLabel('Value', { exact: true }).fill('<script>plain text</script>')
  await frame.getByRole('button', { name: 'Publish value' }).click()
  await page.waitForFunction(() => requests.length === 2)
  assert.equal((await lastRequest(page)).parameters.value, '<script>plain text</script>')
  await page.close()
})
