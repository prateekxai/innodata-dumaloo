'use client'
import { Suspense, useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import { TaskDetail, asset, loadTask } from '@/lib/data'

function Task() {
  const id = useSearchParams().get('id') || ''
  const [t, setT] = useState<TaskDetail | null>(null)
  const [showAns, setShowAns] = useState(false)
  const [overlay, setOverlay] = useState(false)
  const [full, setFull] = useState(false)
  useEffect(() => { if (id) loadTask(id).then(setT).catch(() => setT(null)) }, [id])
  if (!t) return <p className="muted">Loading {id}…</p>
  return (
    <>
      <h1 style={{ fontSize: 22 }}>{t.id}</h1>
      <p className="muted">{t.template} · {t.cell ?? 'single image'} · level {t.level}</p>
      <p style={{ margin: '10px 0' }}>{t.question}</p>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', margin: '8px 0' }}>
        <button className="ghost" onClick={() => setFull(!full)}>{full ? 'Fit to width' : 'Zoom to full size'}</button>
        {t.overlay && <button className="ghost" onClick={() => setOverlay(!overlay)}>{overlay ? 'Hide' : 'Show'} truth overlay</button>}
        <button onClick={() => setShowAns(!showAns)}>{showAns ? 'Hide' : 'Show'} reference answer</button>
      </div>
      <div className={`zoom${full ? ' full' : ''}`}><img src={asset(overlay && t.overlay ? t.overlay : t.image)} alt="task image" /></div>
      {showAns && (<><h3>Reference answer</h3><pre>{JSON.stringify(t.answer)}</pre><h3>Derivation</h3><pre>{t.trace.join('\n')}</pre></>)}
      <h2>Model replies</h2>
      <table><thead><tr><th>Model</th><th>Condition</th><th>Result</th><th>Reply</th></tr></thead><tbody>
        {t.replies.map((r, i) => (
          <tr key={i}><td>{r.model}</td><td>{r.condition}</td>
            <td>{r.excluded ? <span className="pill">excluded: {r.excluded}</span> : r.correct ? <span className="ok">correct</span> : <span className="bad">wrong{r.error ? ` (${r.error})` : ''}</span>}</td>
            <td><pre>{r.raw.slice(0, 600)}</pre></td></tr>
        ))}
      </tbody></table>
      <h2>Validation</h2>
      <p>{Object.entries(t.validation).map(([k, v]) => <span key={k} className="pill">{k}: {v}</span>)}</p>
    </>
  )
}

export default function TaskPage() {
  return <Suspense fallback={<p className="muted">Loading…</p>}><Task /></Suspense>
}
