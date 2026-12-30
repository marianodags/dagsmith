const PREFIX: [number, string][] = [[1e12, 'T'], [1e9, 'G'], [1e6, 'M'], [1e3, 'k'], [1, ''], [1e-3, 'm'], [1e-6, 'µ'], [1e-9, 'n'], [1e-12, 'p'], [1e-15, 'f']]
const PLAIN = /^(dB.*|°.*|deg.*|degrees|%|)$|[²^]/ // a prefix would be wrong or strange here

/** 0.00472, "V" -> "4.72 mV". A value that is not there says so. */
export function eng(value: number | null | undefined, unit = '', digits = 4) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return 'no value'
  const v = Number(value.toPrecision(digits))
  if (PLAIN.test(unit)) return `${v}${unit ? ` ${unit}` : ''}`
  const [size, letter] = v === 0 ? [1, ''] : PREFIX.find(([s]) => Math.abs(v) >= s) ?? PREFIX[PREFIX.length - 1]
  return `${+(v / size).toPrecision(digits)} ${letter}${unit}`
}

const POWER: Record<string, number> = { t: 12, g: 9, meg: 6, k: 3, m: -3, u: -6, µ: -6, μ: -6, n: -9, p: -12, f: -15 }

/** "10k", "4.7u", "1meg" as SPICE reads them, or a plain number. Undefined when it is neither. */
export function read(text: string) {
  const found = /^([+-]?(?:\d+\.?\d*|\.\d+))(?:e([+-]?\d+))?(meg|[tgkmuµμnpf])?$/i.exec(text.trim())
  return found ? Number(`${found[1]}e${Number(found[2] ?? 0) + (POWER[found[3]?.toLowerCase() ?? ''] ?? 0)}`) : undefined // one step, so 4.7u is exactly 4.7e-6
}

/** 0.001 -> "1m": the short way to write a number that `read` gives back exactly. */
export function write(value: number) {
  const plain = String(value)
  return Object.keys(POWER).map((p) => `${+(value / 10 ** POWER[p]).toPrecision(12)}${p}`).filter((t) => read(t) === value && !/e|^-?0\./.test(t.slice(0, -1).replace('me', '')))
    .reduce((best, t) => (t.length < best.length ? t : best), plain)
}
