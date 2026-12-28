import { testReadPanel } from '../../../../tests/panel.mjs'

await testReadPanel({ time: '10:00:00' }, { time: '10:00:01' }, { time: '10:00:02' }, '10:00:02')
