import { testReadPanel } from '../../../../tests/panel.mjs'

await testReadPanel({ temperature_c: null }, { temperature_c: 45.5 }, { temperature_c: 46.5 }, '46.5 °C')
