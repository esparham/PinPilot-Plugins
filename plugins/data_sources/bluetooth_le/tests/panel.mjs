import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('Bluetooth selects a GATT characteristic', async ({ open, lastRequest }) => {
  const ble = await open({
    options: { address: 'AA:BB:CC:DD:EE:FF' },
    replies: { services: { services: [{ uuid: 'service-1', characteristics: [{ uuid: 'char-1', properties: ['read'] }] }] },
      read: { hex: '42', text: 'B', bytes_read: 1 }, write: { written: 1 } },
  })
  await ble.frame.getByRole('button', { name: 'List services' }).click()
  await ble.frame.getByRole('button', { name: 'char-1', exact: true }).click()
  await ble.frame.getByRole('button', { name: 'Read characteristic' }).click()
  await ble.frame.getByText('42', { exact: true }).waitFor()
  assert.deepEqual((await lastRequest(ble.page)).parameters, { characteristic: 'char-1' })
  const response = ble.frame.getByRole('checkbox', { name: 'Write with response' })
  assert.equal(await response.isChecked(), true)
  await response.uncheck()
  await ble.frame.getByLabel('Hexadecimal data').fill('42')
  await ble.frame.getByRole('button', { name: 'Write characteristic' }).click()
  await ble.frame.getByText('Action completed.', { exact: true }).waitFor()
  assert.deepEqual((await lastRequest(ble.page)).parameters, { characteristic: 'char-1', hex: '42', response: false })
  await ble.page.close()
})
