/** Circuit symbols for the example cards. A picture of the idea, not the exact circuit: that is drawn from the netlist after you choose it. */
const R = 'l3 -6l5 12l5 -12l5 12l5 -12l5 12l3 -6', L = 'c0 -11 9 -11 9 0c0 -11 9 -11 9 0c0 -11 9 -11 9 0', DIODE = 'v-7l12 7l-12 7v-7m12 -7v14m0 -7'
const EARTH = 'm-7 0h14m-11 4h8m-6 4h4'
const SYMBOL: Record<string, string> = {
  divider: `M4 18h8${R}h12${R}h8M49 18v10${EARTH}`,
  'rc-charge': 'M4 18h46M50 8v20M58 8v20M58 18h46M20 12v12M14 18h12',
  'rc-lowpass': `M4 12h14${R}h50M76 12v8M66 20h20M66 25h20M76 25v3${EARTH}`,
  rlc: `M4 18h6${R}h8${L}h10M66 9v18M73 9v18M73 18h31`,
  opamp: 'M40 4v28l32-14zM18 11h22M18 25h22M72 18h28M45 11h5M45 25h5M47.5 22.500v5',
  rectifier: `M4 18h40${DIODE}h48`,
  flyback: `M4 24h28${L}h45M20 24V9h20${DIODE}h28v15`,
  buck: `M4 12h16l14-8M36 12h10${L}h31M82 12v8M74 20h16M74 25h16M82 25v3${EARTH}M42 12v5`,
  inverter: 'M36 5v26l28-13zM64 18a3 3 0 1 0 6 0a3 3 0 1 0-6 0M8 18h28M70 18h34',
  nand: 'M36 5h14a13 13 0 0 1 0 26H36zM63 18a3 3 0 1 0 6 0a3 3 0 1 0-6 0M8 11h28M8 25h28M69 18h35',
  'mcu-led': `M10 6h26v24H10zM4 12h6M4 18h6M4 24h6M36 18h18${DIODE}h34M60 6l5-4M66 8l5-4`,
  'thermistor-relay': `M4 18h12${R}h14M22 28l20-22M61 8h18v20H61zM79 18h25M61 28l18-20`,
  'rc-highpass': `M4 12h30M34 5v14M42 5v14M42 12h62M76 12v3l-4 2l8 3l-8 3l8 3l-4 2${EARTH}`,
  zener: `M4 9h10${R}h54M72 9v7M72 16l7 9h-14zM62 18l3-2h14l3-2M72 25v3${EARTH}`,
  'common-emitter': 'M20 18h20M40 8v20M40 14l16-9M40 22l16 9M50 31h6v-5M56 5h20M4 18c3-6 5-6 8 0s5 6 8 0M80 18c4 17 8 17 12 0s8-17 12 0',
  boost: `M4 12h8${L}h9${DIODE}h47M44 12v5M44 20l-6 8M44 28v2${EARTH}M86 12v8M78 20h16M78 25h16M86 25v3${EARTH}`,
  'pwm-load': `M4 26h6v-14h6v14h14v-14h6v14h14v-14h6v14h8M68 18h6${R}h1`,
  battery: 'M10 9h34v18H10zM44 14h5v8h-5M17 18h8M21 14v8M32 18h6M58 28V12h18c10 0 8 14 24 15',
  noise: `M4 18h30${R}h39M40 6l3-4l3 4l3-4l3 4l3-4l3 4`,
}
export const Symbol = ({ id }: { id: string }) => SYMBOL[id] ? (
  <svg aria-hidden viewBox="0 0 108 36" className="mb-2 h-12 w-36 stroke-accent transition group-hover:scale-105 group-hover:drop-shadow-[0_0_6px_var(--color-accent)]" fill="none" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"><path d={SYMBOL[id]} /></svg>
) : null
