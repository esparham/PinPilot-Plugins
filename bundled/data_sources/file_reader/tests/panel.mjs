import { testReadPanel } from '../../../../tests/panel.mjs'

await testReadPanel({}, { contents: false, enabled: false }, { contents: null, enabled: false }, 'null')
