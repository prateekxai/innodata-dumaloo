import type { Metadata } from 'next'
import Link from 'next/link'
import './globals.css'

// Structure kept from our MDRS frontend (app/layout.tsx); content is MDRS DataHall.
export const metadata: Metadata = {
  title: 'MDRS DataHall',
  description: 'Which visual trap breaks an AI operations agent, and do traps compound? Answers fixed by construction.',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>
        <header className="top">
          <Link href="/" className="brand">MDRS DataHall</Link>
          <nav>
            <Link href="/explorer/">Explorer</Link>
            <Link href="/models/">Models</Link>
            <Link href="/beat-the-ai/">Beat the AI</Link>
            <Link href="/about/">About</Link>
          </nav>
        </header>
        <main className="page">{children}</main>
        <footer className="foot">Synthetic consoles; fictional sites and devices. Reference answers are computed from scene data and confirmed by three solvers; no model sets or checks an answer.</footer>
      </body>
    </html>
  )
}
