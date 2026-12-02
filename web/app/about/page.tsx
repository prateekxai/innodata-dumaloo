export default function About() {
  return (
    <>
      <h1>About MDRS DataHall</h1>
      <h2>Method</h2>
      <p>Each task is a synthetic data center shift handover: status panels at 08:00 and 16:00, the power topology, the rear view of every rack, and an alarm log. One PDU fails during the shift. The question asks which servers have no live power feed (offline) and which run on exactly one (at risk), including servers that already had one cable unplugged.</p>
      <p>The scene is sampled from a seed and written as JSON before anything is drawn. The answer is computed from that JSON by a graph search (S1) and confirmed by an independent feed matrix (S2) and by reading the rendered drawing back from the browser's layout record and pixels alone (S3). No language or vision model sets or checks any answer.</p>
      <p>Three traps change only the presentation: A shows device state by LED color alone, B removes the alarm log so the change must be found by comparing the two panels, C draws the topology with crossings in mirrored order and shows racks from the rear. All eight combinations share one scene and one answer.</p>
      <h2>Validation</h2>
      <p>Every task passes: schema, data first, three-solver agreement, pixel probes against the scene, legibility (also after provider resizing), contrast, crossing fairness (at least 30 degrees, 6 px spacing), change visibility, invariance across the 8 variants, answer not in the question, answer balance, near-duplicate detection, Tesseract read-back of every label, and determinism (rebuilt from the seed, byte-identical inside the pinned Docker image). A mutation suite proves each check catches the fault it targets.</p>
      <h2>Reuse</h2>
      <p>Built on Plot Twist's open Visual Task Factory (with the owner's permission): pipeline patterns, grounding and dedup checks, OCR read-back, audit statistics and photo mode. All reused code is kept separate and every change is logged. The showcase reuses the structure of our team's earlier MDRS project.</p>
      <h2>Limitations</h2>
      <ul style={{ paddingLeft: 20 }}>
        <li>Synthetic consoles: realistic in structure, but not screenshots of any real DCIM product.</li>
        <li>One domain (data center power) and one hero question; supporting templates cover charts, counting, clicking and before/after checks.</li>
        <li>Large at-risk sets make exact-match scoring strict; per-set overlap is stored alongside.</li>
        <li>Results shown as SIMULATED come from seeded stand-in models and say nothing about real models.</li>
      </ul>
    </>
  )
}
