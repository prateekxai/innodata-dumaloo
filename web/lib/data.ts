// Data access: the API when NEXT_PUBLIC_API_BASE is set and reachable, otherwise the static JSON
// exported by `mdrs export --format web` into public/data (rules.md 13.3: works without the API).

export const API = process.env.NEXT_PUBLIC_API_BASE || ''
export const BASE = process.env.NEXT_PUBLIC_BASE_PATH || ''

export type Rate = { correct: number; n: number; acc: number | null; lo: number; hi: number }
export type Effect = { value: number | null; lo: number | null; hi: number | null }
export type ModelAnalysis = {
  factorial?: {
    cells?: Record<string, Rate>
    main_effects?: Record<string, Effect>
    compounding?: Record<string, { observed: number | null; predicted: number | null; cr: Effect }>
  }
  funnel?: Record<string, { scenes: number; steps: { probe: string; given_previous_correct: Rate }[]; hero_given_all_probes_correct: Rate }>
  perception?: Record<string, any>
  breaking_points?: Record<string, { curve: Record<string, Rate>; breaking_level: string | null }>
  errors?: { primary_by_cell: Record<string, Record<string, number>>; excluded: Record<string, number> }
}
export type Index = { simulated: boolean; models: string[]; analysis: Record<string, ModelAnalysis>; tasks: number; templates: string[] }
export type TaskRow = { id: string; template: string; cell: string | null; level: string; scene: string; image: string; models: Record<string, boolean | null> }
export type Reply = { model: string; condition: string; raw: string; correct: boolean | null; error: string | null; excluded: string | null }
export type TaskDetail = {
  id: string; template: string; cell: string | null; level: string; scene: string; question: string
  answer: any; answer_type: string; trace: string[]; image: string; overlay: string | null
  validation: Record<string, string>; replies: Reply[]
}

async function getJSON<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}/data/${path}`, { cache: 'no-store' })
  if (!res.ok) throw new Error(`${path}: ${res.status}`)
  return res.json() as Promise<T>
}

export const loadIndex = () => getJSON<Index>('index.json')
export const loadTasks = () => getJSON<TaskRow[]>('tasks.json')
export const loadTask = (id: string) => getJSON<TaskDetail>(`task/${encodeURIComponent(id)}.json`)
export const asset = (p: string) => `${BASE}/data/${p}`

export async function submitHumanAnswer(taskId: string, answer: any, timeMs: number): Promise<{ correct: boolean | null } | null> {
  if (!API) return null
  try {
    const ctrl = new AbortController()
    const timer = setTimeout(() => ctrl.abort(), 6000)
    const res = await fetch(`${API}/human-answers`, {
      method: 'POST', headers: { 'content-type': 'application/json' }, signal: ctrl.signal,
      body: JSON.stringify({ task_id: taskId, answer, time_ms: timeMs, session_id: sessionId() }),
    })
    clearTimeout(timer)
    return res.ok ? res.json() : null
  } catch {
    return null
  }
}

function sessionId(): string {
  try {
    let id = localStorage.getItem('mdrs-session')
    if (!id) { id = crypto.randomUUID(); localStorage.setItem('mdrs-session', id) }
    return id
  } catch {
    return 'anonymous-session'
  }
}

export const pct = (x: number | null | undefined) => (x === null || x === undefined ? '–' : `${Math.round(100 * x)}%`)
export const CELLS = ['A0B0C0', 'A1B0C0', 'A0B1C0', 'A0B0C1', 'A1B1C0', 'A1B0C1', 'A0B1C1', 'A1B1C1']
export const TRAPS: Record<string, string> = { A: 'Color-only state cue', B: 'No alarm log (compare snapshots)', C: 'Crossing topology + true rear view' }
export function sameSets(a: any, b: any): boolean {
  const norm = (v: any) => JSON.stringify(Object.fromEntries(Object.entries(v || {}).map(([k, x]) => [k, Array.isArray(x) ? [...x].map(String).map(s => s.trim().toUpperCase()).sort() : x])))
  return norm(a) === norm(b)
}
