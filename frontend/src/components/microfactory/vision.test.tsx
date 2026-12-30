import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { WorkProvider } from '../../work'
import { VisionLab } from './VisionLab'

const look = { category: 'red', shape: 'square', confidence: 0.93, shape_confidence: 0.88, box: [100, 100, 80, 80], centre: [140, 140], area: 6400, outline: [[100, 100], [180, 100], [180, 180]], why: '100% of it is red', problem: '', ms: 54, picture: 'data:image/jpeg;base64,AA' }
const sample = { ...look, category: 'green', shape: 'disc', why: '98% of it is green', kind: 'shadow', truth: 'green', truth_shape: 'disc' }
const kinds = ['red', 'unknown']
const score = {
  set: 'held_out', source: 'Drawn pictures, not photographs', notes: ['Real photos are still untested'], pictures: 3, asked_for: 4, right: 1, accuracy: 0.333, said_unknown: 1, sure: 0.7,
  classes: [{ name: 'red', pictures: 2, right: 1, false_positives: 1, false_negatives: 1, precision: 0.5, recall: 0.5 }, { name: 'unknown', pictures: 1, right: 0, false_positives: 1, false_negatives: 1, precision: 0, recall: null }],
  confusion: { red: { red: 1, unknown: 1 }, unknown: { red: 1, unknown: 0 } }, wrong_bin: [{ kind: 'another colour', truth: 'unknown', color: 'orange', said: 'red', confidence: 0.8 }], missed: [], shapes: { pictures: 3, right: 2, wrong: 0, unknown: 1 }, ms: { median: 55.3, p95: 83 },
}
let answers: Record<string, unknown>
const sent = (path: string) => vi.mocked(fetch).mock.calls.filter(([url]) => url === `/api${path}`)
beforeEach(() => {
  localStorage.setItem('dagsmith-motion', 'off')
  answers = { '/vision/look': look, '/vision/evaluate': score, '/vision/capture': { ...look, category: 'failed', picture: null, box: null, centre: null, outline: [], problem: 'busy', why: 'The camera is in use by another program' },
    '/vision/cameras': { ffmpeg: true, cameras: [{ id: 'aaaaaaaaaaaa', name: 'Front' }, { id: 'bbbbbbbbbbbb', name: 'Belt' }], note: '' }, '/work': [{ id: 'p1', name: 'Microfactory', status: 'PLANNING', updated_at: '2026-12-30T10:00:00Z', results: [], tasks: [] }], '/hardware/approvals': { approvals: [] } }
  vi.stubGlobal('fetch', vi.fn(async (url: string) => (url.includes('/vision/sample/') ? Response.json(sample) : Response.json(answers[url.replace('/api', '')] ?? null))))
  render(<WorkProvider><VisionLab /></WorkProvider>)
})
afterEach(() => { cleanup(); localStorage.clear(); vi.unstubAllGlobals() })

test('a drawn sample shows the answer next to the truth, and says that it is no photograph', async () => {
  expect(await screen.findByText('98% of it is green.')).toBeTruthy()
  expect(screen.getByText('Really in it').nextSibling?.textContent).toBe('Green, disc')
  expect(screen.getByText('Made by code. These are not photographs')).toBeTruthy()
  await waitFor(() => expect(sent('/vision/sample/19')).toHaveLength(1))
})

test('your own picture goes up as it is, and a too large one never leaves', async () => {
  const input = screen.getByLabelText('Choose a picture'), file = new File(['abc'], 'a.png', { type: 'image/png' })
  fireEvent.change(input, { target: { files: [file] } })
  expect(await screen.findByText('100% of it is red.')).toBeTruthy()
  expect(sent('/vision/look')[0][1]!.body).toBe(file)
  expect(screen.getByRole('img', { name: 'Red, shape square' })).toBeTruthy()
  expect(screen.queryByText('Really in it')).toBeNull()
  const big = new File(['x'], 'b.png')
  Object.defineProperty(big, 'size', { value: 10_000_001 })
  fireEvent.drop(screen.getByText('Drop a picture here, or choose one').closest('label')!, { dataTransfer: { files: [big] } })
  expect(await screen.findByText('The picture is larger than 10 MB')).toBeTruthy()
  expect(sent('/vision/look')).toHaveLength(1)
})

test('the measurement shows mistakes plainly', async () => {
  fireEvent.click(screen.getByRole('button', { name: 'Measure now' }))
  expect(await screen.findByText('33.3%')).toBeTruthy()
  expect(JSON.parse(sent('/vision/evaluate')[0][1]!.body as string)).toEqual({ pictures: 'held_out', count: 100 })
  expect(screen.getByText('Another colour: orange was called red')).toBeTruthy()
  expect(screen.getByText('Only 3 of 4 pictures were judged.')).toBeTruthy()
  expect(screen.getByText('Real photos are still untested')).toBeTruthy()
  expect(screen.getByText('What was there, and what it said').closest('table')!.querySelectorAll('tbody td')).toHaveLength(kinds.length ** 2)
})

test('your own folder is measured in the chosen project', async () => {
  fireEvent.change(screen.getByLabelText('Pictures'), { target: { value: 'own' } })
  await waitFor(() => expect((screen.getByLabelText('Project') as HTMLSelectElement).value).toBe('p1'))
  fireEvent.click(screen.getByRole('button', { name: 'Measure now' }))
  await waitFor(() => expect(sent('/vision/evaluate')).toHaveLength(1))
  expect(JSON.parse(sent('/vision/evaluate')[0][1]!.body as string)).toEqual({ pictures: 'own', project_id: 'p1', folder: 'tests/pictures', count: 200 })
})

test('no camera is listed or opened before a click, and a failure says why', async () => {
  await screen.findByText('98% of it is green.')
  expect(sent('/vision/cameras')).toHaveLength(0)
  fireEvent.click(screen.getByRole('button', { name: 'List cameras' }))
  fireEvent.change(await screen.findByLabelText('Camera'), { target: { value: 'bbbbbbbbbbbb' } })
  expect(sent('/vision/capture')).toHaveLength(0)
  fireEvent.click(screen.getByRole('button', { name: 'Open the camera and take one picture' }))
  expect(await screen.findByText('The camera is in use by another program.')).toBeTruthy()
  expect(JSON.parse(sent('/vision/capture')[0][1]!.body as string)).toEqual({ camera: 'bbbbbbbbbbbb', i_want_to_open_the_camera: true })
  expect(screen.queryByText('Save this picture myself')).toBeNull()
})
