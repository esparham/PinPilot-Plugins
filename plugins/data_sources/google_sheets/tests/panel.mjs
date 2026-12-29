import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('previews spreadsheet cells and appends a row', async ({ open, lastRequest }) => {
  const { page, frame } = await open({
    options: { spreadsheet_id: 'fixture' },
    replies: {
      read_rows: { range: 'Readings!A1:B2', rows: [[22, false], ['ready']], row_count: 2 },
      append_row: { range: 'Readings!A3:B3', row_count: 1 },
    },
  })
  await frame.getByRole('textbox', { name: 'A1 range' }).fill('Readings!A1:B2')
  await frame.getByRole('button', { name: 'Read rows' }).click()
  await frame.getByRole('cell', { name: 'false' }).waitFor()
  await frame.getByRole('textbox', { name: 'Cell 1' }).fill('recorded')
  await frame.getByRole('button', { name: 'Add cell' }).click()
  await frame.getByRole('textbox', { name: 'Cell 2' }).fill('=literal')
  await frame.getByRole('button', { name: 'Append row' }).click()
  await frame.getByText('Row appended · Readings!A3:B3').waitFor()
  assert.deepEqual((await lastRequest(page)).parameters, {
    range: 'Readings!A1:B2', input_mode: 'RAW', values: ['recorded', '=literal'],
  })
  await page.close()
})
