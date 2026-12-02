'use client'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import Heatmap from './Heatmap'
import { Index, loadIndex, pct } from '@/lib/data'

export default function Overview() {
  const [ix, setIx] = useState<Index | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { loadIndex().then(setIx).catch(e => setErr(String(e))) }, [])
  const models = ix ? ix.models.filter(m => ix.analysis[m]?.factorial?.cells) : []
  const allOn = (m: string) => ix?.analysis[m]?.factorial?.cells?.A1B1C1?.acc ?? 1
  const ranked = [...models].sort((a, b) => allOn(b) - allOn(a))
  const shown = ranked.length > 1 ? [ranked[0], ranked[ranked.length - 1]] : ranked
  return (
    <>
      {ix?.simulated && <div className="banner">SIMULATED DATA, NOT REAL MODEL RESULTS. These numbers come from seeded simulated models that exercise the pipeline.</div>}
      <h1>Which visual trap breaks an AI operations agent?</h1>
      <p className="muted">One PDU fails during a data center shift. Which servers are offline, and which are left on a single power feed? Every task is drawn in 8 versions with the same answer; only the presentation changes.</p>
      <div className="card" style={{ margin: '16px 0' }}>
        <h3>In 30 seconds</h3>
        <p>Three traps, each on or off: <b>A</b> the device state is shown only by a colored LED; <b>B</b> there is no alarm log, so the model must compare the 08:00 and 16:00 panels; <b>C</b> the power topology is drawn with crossings in mirrored order and racks are seen from the rear. Because the answer never changes across the 8 versions, any drop in accuracy is caused by perception, and we can test whether traps compound.</p>
      </div>
      {err && <p className="muted">No exported data yet ({err}). Run <code>make web</code>.</p>}
      {shown.map(m => {
        const f = ix!.analysis[m].factorial!
        const cr = f.compounding?.ABC?.cr
        return (
          <section key={m}>
            <h2>{m}</h2>
            <p>Base cell {pct(f.cells?.A0B0C0?.acc)} vs all traps on {pct(f.cells?.A1B1C1?.acc)}{cr?.value != null ? <> · compounding ratio CR(ABC) {cr.value.toFixed(2)} (95% CI {cr.lo?.toFixed(2)}–{cr.hi?.toFixed(2) ?? '∞'})</> : null}. <Link href={`/model/?id=${encodeURIComponent(m)}`}>Full profile</Link></p>
            <Heatmap cells={f.cells || {}} />
          </section>
        )
      })}
      <p style={{ marginTop: 24 }}><Link href="/explorer/">Browse every task</Link> · <Link href="/beat-the-ai/">Try one yourself</Link></p>
    </>
  )
}
