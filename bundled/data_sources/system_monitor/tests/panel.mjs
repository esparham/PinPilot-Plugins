import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('monitor workspaces display live metrics and dispatch manual reads', async ({ open, lastRequest }) => {
  const system = await open({
    options: { disk_path: '/' },
    ports: { cpu_percent: 24, memory_percent: 62, disk_percent: 38, uptime_seconds: 90000 },
    replies: { read: { cpu_percent: 55, memory_percent: 64, disk_percent: 40 } },
  })
  await system.frame.getByRole('progressbar', { name: 'CPU usage' }).waitFor()
  assert.equal(await system.frame.getByRole('progressbar', { name: 'CPU usage' }).getAttribute('value'), '24')
  await system.frame.getByRole('button', { name: 'Refresh metrics' }).click()
  await system.frame.getByText('Action completed.', { exact: true }).waitFor()
  assert.equal((await lastRequest(system.page)).action, 'read')
  assert.equal(await system.frame.getByRole('progressbar', { name: 'CPU usage' }).getAttribute('value'), '55')
  await system.page.close()
})
