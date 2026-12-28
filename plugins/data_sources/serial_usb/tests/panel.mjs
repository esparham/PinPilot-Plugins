import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('serial console sends typed input', async ({ open, lastRequest }) => {
  const serial = await open({
    options: { port: '/dev/ttyUSB0', baud_rate: 115200 },
    replies: { exchange: { text: 'OK', hex: '4f4b', bytes_read: 2 } },
  })
  await serial.frame.getByLabel('Data to send').fill('status')
  await serial.frame.getByRole('button', { name: 'Write and read', exact: true }).click()
  await serial.frame.getByText('OK', { exact: true }).waitFor()
  assert.deepEqual((await lastRequest(serial.page)).parameters, {
    data: 'status', encoding: 'text', line_ending: 'none', max_bytes: 256,
  })
  await serial.page.close()
})
