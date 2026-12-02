'use client'
import { Rate, pct } from '@/lib/data'

// 2 x 4 grid of the 8 trap cells (columns A/B, rows C), one-hue blue ramp by accuracy.
const SEQ = ['#cce3fd', '#b6d5f8', '#9dc8f7', '#84b9f3', '#6aabf1', '#519ced', '#338ced', '#257de0', '#2370cd', '#1b64be', '#1757ac', '#0f4a96', '#0e3d7e']
const ROWS = [['A0B0C0', 'A1B0C0', 'A0B1C0', 'A1B1C0'], ['A0B0C1', 'A1B0C1', 'A0B1C1', 'A1B1C1']]

export default function Heatmap({ cells }: { cells: Record<string, Rate> }) {
  return (
    <div className="heat" role="table" aria-label="Accuracy per trap cell">
      <div className="h" />
      {['A off · B off', 'A on · B off', 'A off · B on', 'A on · B on'].map(h => <div key={h} className="h">{h}</div>)}
      {ROWS.map((row, i) => [
        <div key={`r${i}`} className="h">C {i ? 'on' : 'off'}</div>,
        ...row.map(c => {
          const r = cells[c]
          const idx = r && r.acc !== null ? Math.min(SEQ.length - 1, Math.floor(r.acc * (SEQ.length - 1))) : 0
          return (
            <div key={c} className="c" title={r ? `${c}: ${pct(r.acc)} (${r.correct}/${r.n}), 95% Wilson ${pct(r.lo)}–${pct(r.hi)}` : c}
              style={{ background: r ? SEQ[idx] : 'var(--surface-2)', color: idx >= 8 ? '#fff' : '#191919' }}>
              {r ? pct(r.acc) : '–'}<small>{r ? `${pct(r.lo)}–${pct(r.hi)}` : ''}</small>
            </div>
          )
        }),
      ])}
    </div>
  )
}
