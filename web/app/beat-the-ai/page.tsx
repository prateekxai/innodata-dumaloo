'use client'
import { useEffect, useRef, useState } from 'react'
import { TaskDetail, TaskRow, asset, loadTask, loadTasks, sameSets, submitHumanAnswer } from '@/lib/data'

const split = (s: string) => s.split(/[,;\s]+/).map(x => x.trim().toUpperCase()).filter(x => x && x !== 'NONE')

export default function BeatTheAI() {
  const [task, setTask] = useState<TaskDetail | null>(null)
  const [pool, setPool] = useState<TaskRow[]>([])
  const [off, setOff] = useState('')
  const [risk, setRisk] = useState('')
  const [result, setResult] = useState<{ correct: boolean } | null>(null)
  const started = useRef(Date.now())

  const next = (rows: TaskRow[]) => {
    if (!rows.length) return
    const pick = rows[Math.floor(Math.random() * rows.length)]
    loadTask(pick.id).then(t => { setTask(t); setOff(''); setRisk(''); setResult(null); started.current = Date.now() })
  }
  useEffect(() => {
    loadTasks().then(rows => { const p = rows.filter(r => r.template === 'hero_pdu_failure' && r.cell === 'A1B1C1'); setPool(p); next(p) }).catch(() => setPool([]))
  }, [])

  const submit = async () => {
    if (!task) return
    const answer = { offline: split(off), at_risk: split(risk) }
    const correct = sameSets(answer, task.answer)
    setResult({ correct })
    await submitHumanAnswer(task.id, answer, Date.now() - started.current)  // anonymous; ignored when no API
  }
  if (!task) return <p className="muted">{pool.length ? 'Loading a task…' : 'No tasks exported yet.'}</p>
  return (
    <>
      <h1>Beat the AI</h1>
      <p className="muted">All three traps are on. Zoom in, then answer. Your answer is stored anonymously only when the live API is connected.</p>
      <p style={{ margin: '10px 0' }}>{task.question}</p>
      <div className="zoom full"><img src={asset(task.image)} alt="console" /></div>
      <label><b>Offline servers</b> (comma separated, or none)</label>
      <textarea rows={2} value={off} onChange={e => setOff(e.target.value)} />
      <label><b>At-risk servers</b></label>
      <textarea rows={3} value={risk} onChange={e => setRisk(e.target.value)} />
      <div style={{ margin: '10px 0', display: 'flex', gap: 8 }}>
        <button onClick={submit} disabled={!!result}>Check my answer</button>
        <button className="ghost" onClick={() => next(pool)}>Another task</button>
      </div>
      {result && (
        <div className="card">
          <p>{result.correct ? <span className="ok">Correct: both sets match.</span> : <span className="bad">Not quite.</span>}</p>
          <h3>Reference answer</h3><pre>{JSON.stringify(task.answer)}</pre>
          <h3>How the models did</h3>
          <ul>{task.replies.filter(r => r.condition === 'image').map((r, i) => <li key={i}>{r.model}: {r.excluded ? 'excluded' : r.correct ? 'correct' : `wrong (${r.error ?? 'other'})`}</li>)}</ul>
        </div>
      )}
    </>
  )
}
