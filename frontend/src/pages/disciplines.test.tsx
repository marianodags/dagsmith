import { cleanup, render, screen, within } from '@testing-library/react'
import { afterEach, expect, test } from 'vitest'
import { CalculationView, type Calculation } from './DisciplineViews'

afterEach(cleanup)
const input = (name: string, basis: Calculation['calculations'][0]['inputs'][0]['basis'], source: string) => ({ name, label: name, value: 3, unit: 'A', basis, source })
const made = (more = {}): Calculation => ({
  calculations: [{
    id: 'fuse_size', name: 'Fuse size', about: 'F1', formula: 'I_load · factor ≤ I_fuse', verdict: 'warn',
    inputs: [input('Load', 'circuit', 'The circuit: normal work'), input('Plug', 'maker', 'JST: 3 A. https://www.jst-mfg.com/xh'), input('Headroom', 'assumed', 'A usual reserve')],
    results: [{ label: 'Smallest fuse', value: 1.5, unit: 'A' }, { label: 'Time', value: null, unit: 's' }],
    checks: [{ value: 'Fuse rating', rule: 'at least', limit: 'Smallest fuse', is: 2, limit_is: 1.5, unit: 'A', margin_percent: 33.3, verdict: 'pass' }],
    sensitivity: { moved_percent: 20, flips: false, alone: [], not_moved: [], text: 'The answer stays the same' }, ...more,
  }], assumptions: [], warnings: ['On paper only'], not_covered: [], open_questions: ['Which fuse is bought?'],
})

test('a calculation shows its formula, where each number comes from, its margin and its limits', () => {
  render(<CalculationView c={made({ assumes: 'An even load', limits: 'Only its curve says when a fuse opens' })} />)
  expect(screen.getByText('I_load · factor ≤ I_fuse')).toBeTruthy()
  expect(screen.getByText('An even load.', { exact: false })).toBeTruthy()
  expect(screen.getByText('Only its curve says when a fuse opens.', { exact: false }).textContent).toMatch(/^Limits of this formula:/)
  const inputs = within(screen.getByRole('table', { name: 'Inputs' }))
  expect(['Circuit', 'Maker’s page', 'Assumed'].map((x) => inputs.getByText(x).className)).toEqual(['', '', 'text-warn'])
  expect(inputs.getByRole('link').getAttribute('href')).toBe('https://www.jst-mfg.com/xh')
  expect(screen.getByText('33.3%')).toBeTruthy()
  expect(screen.getByText('no solution')).toBeTruthy()
  expect(screen.getByText('Which fuse is bought?')).toBeTruthy()
})

test('a result from before the limits were written still shows', () => {
  render(<CalculationView c={made()} />)
  expect(screen.getByText('Smallest fuse', { selector: 'th' })).toBeTruthy()
  expect(screen.queryByText('Limits of this formula:')).toBeNull()
})
