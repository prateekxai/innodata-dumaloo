'use client'
import { useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { CELLS, Index, TaskRow, asset, loadIndex, loadTasks } from '@/lib/data'

export default function Explorer() {
  const [rows, setRows] = useState<TaskRow[]>([])
  const [ix, setIx] = useState<Index | null>(null)
  const [f, setF] = useState({ template: '', cell: '', model: '', outcome: '' })
  useEffect(() => { loadTasks().then(setRows).catch(() => setRows([])); loadIndex().then(setIx).catch(() => null) }, [])
  const templates = useMemo(() => Array.from(new Set(rows.map(r => r.template))).sort(), [rows])
  const shown = rows.filter(r => (!f.template || r.template === f.template) && (!f.cell || r.cell === f.cell) &&
    (!f.model || !f.outcome || (f.outcome === 'correct' ? r.models[f.model] === true : r.models[f.model] === false)))
  const set = (k: string) => (e: React.ChangeEvent<HTMLSelectElement>) => setF({ ...f, [k]: e.target.value })
  return (
    <>
      <h1>Task explorer</h1>
      {ix?.simulated && <div className="banner">SIMULATED DATA, NOT REAL MODEL RESULTS.</div>}
      <div className="filters">
        <select value={f.template} onChange={set('template')} aria-label="Template"><option value="">All templates</option>{templates.map(t => <option key={t}>{t}</option>)}</select>
        <select value={f.cell} onChange={set('cell')} aria-label="Cell"><option value="">All cells</option>{CELLS.map(c => <option key={c}>{c}</option>)}</select>
        <select value={f.model} onChange={set('model')} aria-label="Model"><option value="">Any model</option>{ix?.models.map(m => <option key={m}>{m}</option>)}</select>
        <select value={f.outcome} onChange={set('outcome')} aria-label="Outcome"><option value="">Any outcome</option><option value="correct">Correct</option><option value="wrong">Wrong</option></select>
        <span className="muted">{shown.length} of {rows.length} tasks</span>
      </div>
      <div className="grid">
        {shown.slice(0, 120).map(r => (
          <Link key={r.id} href={`/task/?id=${encodeURIComponent(r.id)}`} className="card">
            <img src={asset(r.image)} alt={r.id} loading="lazy" />
            <p style={{ fontSize: 13, marginTop: 6 }}><b>{r.template}</b> {r.cell && <span className="pill">{r.cell}</span>}</p>
            <p className="muted" style={{ fontSize: 12 }}>{Object.entries(r.models).map(([m, c]) => `${m}: ${c === null ? 'excluded' : c ? 'right' : 'wrong'}`).join(' · ')}</p>
          </Link>
        ))}
      </div>
      {shown.length > 120 && <p className="muted">Showing the first 120; narrow the filters.</p>}
    </>
  )
}
