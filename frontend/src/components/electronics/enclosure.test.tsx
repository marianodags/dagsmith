import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'
import { EnclosureHandoff } from './Enclosure'

afterEach(() => { cleanup(); vi.unstubAllGlobals() })

test('enclosure preview uses entered dimensions and clears when edited', async () => {
  const inputs = { board_thickness: 1.6, component_height: 12, standoff_height: 5, side_clearance: 2,
    top_clearance: 3, wall: 2, floor: 2, mounts: [] }
  const fetch = vi.fn(async () => Response.json({
    board_id: 'b1', project_id: 'p1', board_status: 'rule_checked', inputs,
    dimensions_mm: { board_width: 100, board_height: 60, outer_width: 108, outer_height: 68, outer_depth: 23.6, board_offset: 4 },
    source: 'cube([108,68,23.6]);', limitations: ['Open tray only.'],
  }))
  vi.stubGlobal('fetch', fetch)
  render(<EnclosureHandoff boardId="b1" />)
  for (const [label, value] of [['Board thickness', '1.6'], ['Height above board', '12'], ['Standoff height', '5'],
    ['Side clearance', '2'], ['Top clearance', '3'], ['Wall thickness', '2'], ['Floor thickness', '2']]) {
    fireEvent.change(screen.getByLabelText(label), { target: { value } })
  }
  fireEvent.click(screen.getByRole('button', { name: 'Preview enclosure' }))
  expect(await screen.findByRole('img', { name: 'Isometric projection of the open tray' })).toBeTruthy()
  expect(fetch).toHaveBeenCalledWith('/api/electronics/boards/b1/enclosure', expect.objectContaining({
    method: 'POST', body: JSON.stringify(inputs),
  }))
  fireEvent.change(screen.getByLabelText('Wall thickness'), { target: { value: '3' } })
  expect(screen.queryByRole('button', { name: 'Download handoff ZIP' })).toBeNull()
})
