/** One line drawing for the top of each page. Only decoration: it shows no data. */
const cube = (x: number, y: number, s: number) =>
  `M${x} ${y}l${s} ${-s / 2}l${s} ${s / 2}l${-s} ${s / 2}zM${x} ${y}v${s}l${s} ${s / 2}v${-s}M${x + 2 * s} ${y}v${s}l${-s} ${s / 2}`
const ring = (x: number, y: number, r: number) => `M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`
const hub: [number, number][] = [[70, 28], [52, 78], [130, 98], [255, 96], [300, 48], [232, 20], [148, 18]]
const lamp = (x: number, y: number) => ring(x, y, 4)
const ART = {
  projects: [cube(30, 62, 22), cube(96, 40, 30), cube(178, 54, 24), cube(244, 34, 32), 'M10 108H310', 'M52 95V108M126 100V108M202 102V108M276 98V108'],
  workspace: ['M40 100h250v10H40z', Array.from({ length: 24 }, (_, i) => `M${50 + i * 10} 100v${i % 5 ? 3 : 6}`).join(''), 'M200 12l-34 76M200 12l34 76M183 50h34', ring(200, 10, 5), 'M150 84a56 56 0 0 0 100 0', 'M60 26h70v50H60zM60 51h70M95 26v50', ring(95, 51, 14)],
  electronics: ['M130 36h60v48h-60z', ring(140, 46, 2.5), 'M130 46H92L74 28H18', 'M130 60H40', 'M130 74H98L78 94H20', 'M190 46h30l20-20h62', 'M190 60h112', 'M190 74h34l20 20h46', 'M146 36V8M160 36V16h40M174 84v28M160 84v16H110',
    lamp(14, 28), lamp(36, 60), lamp(16, 94), lamp(306, 26), lamp(306, 60), lamp(294, 94), lamp(146, 6), lamp(204, 16), lamp(174, 114), lamp(106, 100)],
  testing: [ring(210, 60, 50), ring(210, 60, 34), ring(210, 60, 17), 'M150 60h120M210 2v116', ...Array.from({ length: 24 }, (_, i) => {
    const a = i * Math.PI / 12, at = (r: number) => `${(210 + r * Math.cos(a)).toFixed(1)} ${(60 + r * Math.sin(a)).toFixed(1)}`
    return `M${at(50)}L${at(i % 6 ? 54 : 58)}`
  }), 'M20 100h110M20 78h70M20 56h90M20 34h50'],
  agents: [ring(185, 60, 16), ring(185, 60, 8), ...hub.map(([x, y]) => ring(x, y, 7)), ...hub.map(([x, y]) => `M185 60L${x} ${y}`), 'M70 28L52 78L130 98M255 96L300 48L232 20'],
  knowledge: ['M180 30c-24-14-54-14-80-6v70c26-8 56-8 80 6c24-14 54-14 80-6V24c-26-8-56-8-80 6zM180 30v70', 'M116 42c16-4 34-3 48 3M116 56c16-4 34-3 48 3M116 70c16-4 34-3 48 3M244 42c-16-4-34-3-48 3M244 56c-16-4-34-3-48 3M244 70c-16-4-34-3-48 3', 'M20 34h56M34 52h42M12 70h64M42 88h34M284 34h26M284 52h18M284 70h30'],
  safety: ['M200 6l46 16v34c0 28-20 46-46 56c-26-10-46-28-46-56V22z', 'M200 20l32 11v26c0 20-14 33-32 41c-18-8-32-21-32-41V31z', 'M186 58l10 10l20-22', 'M20 60h110M270 60h40', ring(134, 60, 4), ring(266, 60, 4), 'M40 38h70M30 82h90'],
  settings: ['M30 28h270M30 60h270M30 92h270', ring(110, 28, 9), ring(228, 60, 9), ring(158, 92, 9), 'M60 20v16M280 20v16M60 52v16M280 52v16M60 84v16M280 84v16'],
  academic: ['M110 14h80l24 24v78h-104zM190 14v24h24', 'M78 34v92h110', 'M130 58h52M130 74h52M130 90h36', 'M250 30l18 18M262 22l16 16', 'M20 40h40M20 60h30M20 80h44', 'M286 62h30M286 78h22'],
}
export type Art = keyof typeof ART

export const PageArt = ({ art, aside = false }: { art: Art; aside?: boolean }) => (
  <svg aria-hidden viewBox="0 0 320 120" fill="none" strokeWidth="1.25" strokeLinecap="round" strokeLinejoin="round"
    className={`pointer-events-none absolute top-1/2 h-32 ${aside ? 'right-72 max-xl:hidden' : 'right-0'} -translate-y-1/2 stroke-accent [mask-image:linear-gradient(90deg,transparent,#000_45%)] max-md:hidden`}>
    <path d={ART[art].join('')} opacity="0.3" />
    {ART[art].map((d, i) => <path key={i} d={d} pathLength={100} className="animate-flow" style={{ strokeDasharray: '9 91', animationDelay: `${-(i * 0.7) % 6}s` }} />)}
  </svg>
)
