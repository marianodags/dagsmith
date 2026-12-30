import { expect, test } from 'vitest'
import registry from '../../../backend/dagsmith/agents.py?raw'
import source from './Family.tsx?raw'

test('every agent of the backend has its own picture and a color', () => {
  const agents = [...registry.matchAll(/Agent\("(\w+)"/g)].map((m) => m[1])
  expect(agents.length).toBeGreaterThan(20)
  for (const id of agents) {
    expect(source, id).toContain(`  ${id}: 'M`)
    expect(source, id).toContain(`'${id}'`)
  }
})
