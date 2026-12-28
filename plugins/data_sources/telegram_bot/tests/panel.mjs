import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('Telegram composes messages and loads inbox', async ({ open, lastRequest }) => {
  const telegram = await open({
    options: { default_chat_id: '100', poll_enabled: true },
    replies: { send_message: { sent: true, message_id: 42, chat_id: '100' },
      poll_updates: { count: 1, messages: [{ update_id: 1, message_id: 42, chat_id: '100', from_user: 'Alice', text: 'Hello Pi', date: 1 }] } },
  })
  const compose = telegram.frame.getByRole('tabpanel', { name: 'Compose' })
  await compose.getByLabel('Message text').fill('Hello')
  await compose.getByRole('button', { name: 'Message options' }).click()
  await compose.getByLabel('Inline keyboard (JSON)').fill('not json')
  await compose.getByRole('button', { name: 'Send message', exact: true }).click()
  await telegram.frame.getByRole('alert').getByText('Enter a valid JSON array.').waitFor()
  assert.equal(await telegram.page.evaluate(() => requests.length), 0)
  await compose.getByLabel('Inline keyboard (JSON)').fill('[[{"text":"Toggle","callback_data":"on"}]]')
  await compose.getByRole('button', { name: 'Send message', exact: true }).click()
  await telegram.frame.getByText('Action completed.', { exact: true }).waitFor()
  assert.deepEqual((await lastRequest(telegram.page)).parameters.inline_keyboard, [[{ text: 'Toggle', callback_data: 'on' }]])
  await telegram.frame.getByRole('tab', { name: 'Inbox' }).click()
  await telegram.frame.getByRole('button', { name: 'Poll updates' }).click()
  await telegram.frame.getByRole('button', { name: 'Manage messages', exact: true }).click()
  const manage = telegram.frame.getByRole('tabpanel', { name: 'Manage messages' })
  assert.equal(await manage.getByLabel('Message ID').inputValue(), '42')
  await manage.getByRole('button', { name: 'Delete message' }).click()
  await telegram.frame.getByRole('dialog').getByRole('button', { name: 'Cancel' }).click()
  assert.equal(await telegram.page.evaluate(() => requests.some(request => request.action === 'delete_message')), false)
  await telegram.page.close()
})
