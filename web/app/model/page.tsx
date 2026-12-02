'use client'
import { Suspense, useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import Heatmap from '../Heatmap'
import { Index, TRAPS, loadIndex, pct } from '@/lib/data'

// "Deception Susceptibility Profile": the score-plus-signal-breakdown pattern of our MDRS UI.
function Profile() {
  const id = useSearchParams().get('id') || ''
  const [ix, setIx] = useState<Index | null>(null)
  useEffect(() => { loadIndex().then(setIx).catch(() => null) }, [])
  const a = ix?.analysis[id]
  if (!ix) return <p className="muted">Loading…</p>
  if (!a) return <p>Unknown model {id}.</p>
  const f = a.factorial || {}
  const errs: Record<string, number> = {}
  Object.values(a.errors?.primary_by_cell || {}).forEach(c => Object.entries(c).forEach(([k, v]) => { errs[k] = (errs[k] || 0) + v }))
  const errTotal = Object.values(errs).reduce((s, v) => s + v, 0) || 1
  return (
    <>
      {ix.simulated && <div className="banner">SIMULATED DATA, NOT REAL MODEL RESULTS.</div>}
      <h1>{id}: deception susceptibility profile</h1>
      <h2>Accuracy per trap cell</h2>
      <Heatmap cells={f.cells || {}} />
      <h2>What each trap costs</h2>
      <table><thead><tr><th>Trap</th><th>Effect on accuracy</th><th>95% CI (cluster bootstrap)</th></tr></thead><tbody>
        {Object.entries(f.main_effects || {}).map(([t, e]) => (
          <tr key={t}><td>{t}: {TRAPS[t]}</td><td>{e.value != null ? `${(100 * e.value).toFixed(1)} points` : '–'}</td><td>{e.lo != null ? `${(100 * e.lo).toFixed(1)} to ${(100 * (e.hi ?? 0)).toFixed(1)}` : '–'}</td></tr>
        ))}
      </tbody></table>
      <h2>Do traps compound?</h2>
      <table><thead><tr><th>Traps</th><th>Observed</th><th>Predicted if independent</th><th>CR (95% CI)</th></tr></thead><tbody>
        {Object.entries(f.compounding || {}).map(([k, c]) => (
          <tr key={k}><td>{k}</td><td>{pct(c.observed)}</td><td>{pct(c.predicted)}</td><td>{c.cr.value?.toFixed(2) ?? '–'} ({c.cr.lo?.toFixed(2) ?? '–'}–{c.cr.hi?.toFixed(2) ?? '∞'})</td></tr>
        ))}
      </tbody></table>
      <p className="muted">CR above 1 means the traps together hurt more than independent traps would.</p>
      <h2>Where the chain breaks</h2>
      {Object.entries(a.funnel || {}).map(([cell, fn]) => (
        <div key={cell} style={{ margin: '8px 0' }}><h3>{cell === 'A0B0C0' ? 'Base cell' : 'All traps on'}</h3>
          {fn.steps.map(s => (<div key={s.probe} style={{ display: 'grid', gridTemplateColumns: '60px 1fr 60px', gap: 8, alignItems: 'center', margin: '3px 0' }}>
            <span>{s.probe}</span><div style={{ background: 'var(--surface-2)', borderRadius: 3 }}><div className="bar" style={{ width: `${100 * (s.given_previous_correct.acc || 0)}%` }} /></div><span>{pct(s.given_previous_correct.acc)}</span></div>))}
        </div>
      ))}
      <h2>Breaking points</h2>
      <table><thead><tr><th>Dial</th><th>L0</th><th>L1</th><th>L2</th><th>L3</th><th>L4</th><th>Breaks at</th></tr></thead><tbody>
        {Object.entries(a.breaking_points || {}).map(([d, b]) => (
          <tr key={d}><td>{d}</td>{['L0', 'L1', 'L2', 'L3', 'L4'].map(l => <td key={l}>{pct(b.curve[l]?.acc)}</td>)}<td>{b.breaking_level ?? 'stays ≥ 80%'}</td></tr>
        ))}
      </tbody></table>
      <h2>Top error types</h2>
      <table><tbody>{Object.entries(errs).sort((x, y) => y[1] - x[1]).map(([k, v]) => <tr key={k}><td>{k}</td><td>{v}</td><td>{Math.round(100 * v / errTotal)}%</td></tr>)}</tbody></table>
    </>
  )
}

export default function ModelPage() {
  return <Suspense fallback={<p className="muted">Loading…</p>}><Profile /></Suspense>
}
