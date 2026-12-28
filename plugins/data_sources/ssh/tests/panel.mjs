import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('SSH renders command results', async ({ open, lastRequest }) => {
  const ssh = await open({
    options: { host: 'test.local', username: 'pi' },
    replies: { execute: { ok: false, exit_code: 1, stdout: '', stderr: 'Command failed' } },
  })
  await ssh.frame.getByLabel('Command', { exact: true }).fill('echo test')
  await ssh.frame.getByRole('button', { name: 'Execute command' }).click()
  await ssh.frame.getByText('Command failed', { exact: true }).waitFor()
  assert.deepEqual((await lastRequest(ssh.page)).parameters, { command: 'echo test' })
  assert.equal(await ssh.frame.getByRole('tab', { name: 'Standard error' }).getAttribute('aria-selected'), 'true')
  await ssh.page.close()
})
