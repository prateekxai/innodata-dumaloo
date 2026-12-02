'use client'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { Index, loadIndex, pct } from '@/lib/data'

export default function Models() {
  const [ix, setIx] = useState<Index | null>(null)
  useEffect(() => { loadIndex().then(setIx).catch(() => null) }, [])
  return (
    <>
      <h1>Models</h1>
      {ix?.simulated && <div className="banner">SIMULATED DATA, NOT REAL MODEL RESULTS.</div>}
      <table><thead><tr><th>Model</th><th>Base cell</th><th>All traps on</th><th>CR(ABC)</th><th /></tr></thead><tbody>
        {ix?.models.map(m => {
          const f = ix.analysis[m]?.factorial
          return (<tr key={m}><td>{m}</td><td>{pct(f?.cells?.A0B0C0?.acc)}</td><td>{pct(f?.cells?.A1B1C1?.acc)}</td>
            <td>{f?.compounding?.ABC?.cr?.value?.toFixed(2) ?? '–'}</td><td><Link href={`/model/?id=${encodeURIComponent(m)}`}>Profile</Link></td></tr>)
        })}
      </tbody></table>
    </>
  )
}
