import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('checks health and submits a measurement with a decimal field and tag', async ({ open, lastRequest }) => {
  const { page, frame } = await open({
    options: { url: 'http://influxdb.local:8086', organization: 'Home', bucket: 'Sensors' },
    replies: { check_health: { ok: true }, write_point: { written: true, measurement: 'greenhouse' } },
  })
  await frame.getByRole('button', { name: 'Check server health' }).click()
  await frame.getByText(/The server reports healthy/).waitFor()
  await frame.getByRole('textbox', { name: 'Measurement' }).fill('greenhouse')
  await frame.getByRole('textbox', { name: 'Name 1' }).fill('temperature')
  await frame.getByRole('textbox', { name: 'Value 1' }).fill('22')
  await frame.getByRole('button', { name: 'Add tag' }).click()
  await frame.getByRole('textbox', { name: 'Name 1' }).last().fill('room')
  await frame.getByRole('textbox', { name: 'Value 1' }).last().fill('south')
  await frame.getByRole('button', { name: 'Write point' }).click()
  await frame.getByText('Point written · greenhouse').waitFor()
  assert.deepEqual((await lastRequest(page)).parameters, {
    measurement: 'greenhouse', fields: { temperature: 22 }, decimal_fields: ['temperature'],
    tags: { room: 'south' }, timestamp: '',
  })
  await page.close()
})
