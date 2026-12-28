import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('Email prevents overlapping reads, validates compose, and confirms deleting contacts', async ({ open, lastRequest, send }) => {
  const { page, frame } = await open({
    options: { email_address: 'test@example.com' },
    replies: {
      list_folders: { folders: [{ name: 'INBOX' }] },
      list_messages: { messages: [{ uid: '1', subject: 'Test message', from: 'sender@example.com', seen: false }] },
      read_message: { message: { uid: '1', subject: 'Test message', text_body: 'Message content', seen: true } },
      list_contacts: { contacts: [{ name: 'Test contact', email: 'contact@example.com', href: '/test/contact' }] },
    },
  })
  await frame.getByRole('button', { name: /sender@example.com/ }).waitFor()
  await page.evaluate(() => { window.autoReply = false })
  await frame.getByRole('button', { name: /sender@example.com/ }).click()
  assert.equal(await frame.getByRole('button', { name: 'Compose', exact: true }).isDisabled(), true)
  await page.waitForFunction(() => requests.at(-1)?.action === 'read_message')
  const read = await lastRequest(page)
  await send(page, { type: 'event', event: 'email_received', payload: { uid: '2', folder: 'INBOX' } })
  await send(page, { type: 'actionResult', id: read.id, result: { message: { uid: '1', subject: 'Test message', text_body: 'Message content', seen: true } } })
  await frame.getByText('Message content', { exact: true }).waitFor()
  await page.waitForFunction(() => requests.at(-1)?.action === 'list_messages')
  const refresh = await lastRequest(page)
  await send(page, { type: 'actionResult', id: refresh.id, result: { messages: [
    { uid: '2', subject: 'New arrival', from: 'sender@example.com', seen: false },
    { uid: '1', subject: 'Test message', from: 'sender@example.com', seen: true },
  ] } })
  await frame.getByText('New arrival', { exact: true }).waitFor()
  await frame.getByText('Message content', { exact: true }).waitFor()
  await page.evaluate(() => { window.autoReply = true })
  await frame.getByRole('button', { name: 'Compose', exact: true }).click()
  const compose = frame.getByRole('dialog', { name: 'New email', exact: true })
  const before = await page.evaluate(() => requests.length)
  await compose.getByRole('button', { name: 'Send', exact: true }).click()
  assert.equal(await page.evaluate(() => requests.length), before)
  await compose.getByLabel('To', { exact: true }).fill('recipient@example.com')
  await compose.getByLabel('Subject', { exact: true }).fill('A test subject')
  await compose.getByRole('button', { name: 'Send', exact: true }).click()
  await frame.getByText('Email sent to recipient@example.com.', { exact: true }).waitFor()
  assert.equal((await lastRequest(page)).action, 'send_email')
  await frame.getByRole('tab', { name: 'Contacts', exact: true }).click()
  await frame.getByText('Test contact', { exact: true }).waitFor()
  await frame.getByRole('button', { name: 'Delete', exact: true }).click()
  await frame.getByRole('alertdialog').getByText('Permanently delete "Test contact"?', { exact: true }).waitFor()
  await frame.getByRole('alertdialog').getByRole('button', { name: 'Cancel' }).click()
  assert.equal(await page.evaluate(() => requests.some(request => request.action === 'delete_contact')), false)
  await page.close()
})
