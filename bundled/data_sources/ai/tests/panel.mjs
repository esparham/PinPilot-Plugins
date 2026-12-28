import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('AI validates JSON before dispatch and preserves structured inputs', async ({ open, lastRequest }) => {
  const { page, frame } = await open( { options: { provider: 'local', model: 'test-model' }, replies: { generate: { text: 'Generated answer' }, run: { answer: 42 } } })
  await frame.getByLabel('Context (JSON, optional)', { exact: true }).fill('{bad')
  await frame.getByRole('button', { name: 'Generate', exact: true }).click()
  await frame.getByRole('alert').getByText('Enter valid JSON with finite numbers.').waitFor()
  assert.equal(await page.evaluate(() => requests.length), 0)
  await frame.getByLabel('Context (JSON, optional)', { exact: true }).fill('{"enabled":false,"values":[0,null]}')
  await frame.getByRole('button', { name: 'Generate', exact: true }).click()
  await frame.getByText('Action completed.', { exact: true }).waitFor()
  assert.deepEqual((await lastRequest(page)).parameters.context, { enabled: false, values: [0, null] })
  await frame.getByText('Generated answer', { exact: true }).waitFor()
  await page.close()
})
