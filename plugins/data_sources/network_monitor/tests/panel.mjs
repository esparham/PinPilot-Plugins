import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('network monitor displays live status', async ({ open, lastRequest }) => {
  const network = await open({
    options: { host: 'test.local', method: 'tcp', port: 443 },
    ports: { online: true, latency_ms: 12.5 },
    replies: { check: { online: false, latency_ms: null } },
  })
  await network.frame.getByText('test.local:443', { exact: true }).waitFor()
  await network.frame.getByText('12.5 ms', { exact: true }).waitFor()
  await network.frame.getByRole('button', { name: 'Check now' }).click()
  await network.frame.getByText('Offline', { exact: true }).waitFor()
  assert.equal((await lastRequest(network.page)).action, 'check')
  await network.page.close()
})
