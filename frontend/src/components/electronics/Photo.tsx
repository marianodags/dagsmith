/** Real photos of kinds of parts. Never the exact part of a circuit, and every place that shows one says so. Sources: photos/SOURCES.md. */
const FILES = import.meta.glob<string>('./photos/*.jpg', { eager: true, import: 'default', query: '?url' })
const NAMES = {
  battery: 'Lithium battery cells', ceramic: 'Ceramic capacitor', coil: 'Coil', diode: 'Diodes', electrolytic: 'Electrolytic capacitors', esp32: 'ESP32 chip', led: 'Red LED',
  mosfet: 'Power MOSFET', motor: 'Small DC motor', opamp: 'Op-amp chip', relay: 'Relay', resistor: 'Resistors', zener: 'Zener diodes',
}
export type PhotoName = keyof typeof NAMES

const EXAMPLES: Record<string, PhotoName[]> = {
  divider: ['resistor'], 'rc-charge': ['resistor', 'ceramic'], 'rc-lowpass': ['resistor', 'ceramic'], 'rc-highpass': ['ceramic', 'resistor'], rlc: ['resistor', 'coil', 'ceramic'],
  opamp: ['opamp', 'resistor'], 'common-emitter': ['resistor', 'electrolytic'], rectifier: ['diode', 'resistor'], zener: ['zener', 'resistor'], flyback: ['mosfet', 'coil', 'diode'],
  buck: ['coil', 'diode', 'electrolytic'], boost: ['coil', 'diode', 'electrolytic'], 'pwm-load': ['mosfet', 'resistor'], inverter: ['mosfet'], nand: ['mosfet'],
  'mcu-led': ['esp32', 'led', 'resistor'], 'thermistor-relay': ['relay', 'mosfet', 'diode'], noise: ['resistor'], battery: ['battery'],
}

/** The photo that fits a part of a netlist, or none. A wrong photo is worse than no photo. */
export function photoOf(ref: string, value: string, model = '', text = ''): PhotoName | undefined {
  switch (ref[0]?.toUpperCase()) {
    case 'R': return 'resistor'
    case 'L': return 'coil'
    case 'M': return 'mosfet'
    case 'D': return /\bBV\s*=/i.test(text) ? 'zener' : /led|^red$/i.test(model) ? 'led' : 'diode'
    case 'C': { // from about 10 uF up it is mostly an electrolytic one
      const [, number, unit] = /^([\d.]+)([munpf])/i.exec(value) ?? []
      if (!unit) return undefined
      return /m/i.test(unit) || (/u/i.test(unit) && Number(number) >= 10) ? 'electrolytic' : 'ceramic'
    }
  }
}

const Picture = ({ name, alt, className }: { name: PhotoName; alt: string; className: string }) => (
  <img src={FILES[`./photos/${name}.jpg`]} alt={alt} title={NAMES[name]} loading="lazy" width={320} height={320} className={`aspect-square h-auto rounded-md border border-line bg-white object-cover ${className}`} />
)
/** On a card the text names the circuit, so a screen reader skips the photos. */
export const ExamplePhotos = ({ id }: { id: string }) => EXAMPLES[id] ? <span className="mb-2 flex gap-2">{EXAMPLES[id].map((n) => <Picture key={n} name={n} alt="" className="min-w-0 max-w-24 flex-1" />)}</span> : null
export const Photo = ({ name }: { name: PhotoName }) => (
  <figure className="w-32"><Picture name={name} alt={NAMES[name]} className="w-full" /><figcaption className="mt-1 text-xs text-dim">{NAMES[name]}. An example, not your exact part.</figcaption></figure>
)
