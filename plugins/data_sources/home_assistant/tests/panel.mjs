import assert from 'node:assert/strict'
import { testPanel } from '../../../../tests/panel.mjs'

await testPanel('finds an entity, reads state, and submits a service call', async ({ open, lastRequest }) => {
  const { page, frame } = await open({
    options: { url: 'http://homeassistant.local:8123' },
    replies: {
      list_entities: { entities: [{ entity_id: 'light.workshop', name: 'Workshop', state: 'off' }] },
      read_entity: { entity_id: 'light.workshop', state: 'off', attributes: { brightness: 120 } },
      call_service: { ok: true, changed_entities: ['light.workshop'] },
    },
  })
  await frame.getByRole('button', { name: 'Load entities' }).click()
  await frame.getByRole('textbox', { name: 'Filter entities' }).fill('missing')
  await frame.getByText('No entities match the filter.').waitFor()
  await frame.getByRole('textbox', { name: 'Entity ID' }).fill('light.workshop')
  await frame.getByRole('button', { name: 'Read entity' }).click()
  await frame.getByText(/"brightness": 120/).waitFor()
  await frame.getByRole('textbox', { name: 'Service', exact: true }).fill('light.turn_on')
  await frame.getByRole('textbox', { name: 'Service data (JSON object)' }).fill('[]')
  await frame.getByRole('button', { name: 'Call service' }).click()
  await frame.getByRole('alert').getByText('Enter a valid JSON object for service data.').waitFor()
  assert.equal((await lastRequest(page)).action, 'read_entity')
  await frame.getByRole('textbox', { name: 'Service data (JSON object)' }).fill('{"brightness": 120}')
  await frame.getByRole('button', { name: 'Call service' }).click()
  await frame.getByText('Home Assistant accepted the action.').waitFor()
  assert.deepEqual((await lastRequest(page)).parameters, {
    entity_id: 'light.workshop', service: 'light.turn_on', data: { brightness: 120 },
  })
  await page.close()
})
