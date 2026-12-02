# Slides (7) — MDRS DataHall

Use the organizer's template if one is provided (HUMAN_TODO.md step 12). Every number on a slide must
come from `results/final/` (rules.md 9.7); placeholders are marked {from results}.

## 1. Problem
- AI operations agents read consoles and act. One misread takes customer services offline.
- Hero question on one screen: after a PDU fails, which servers are offline, which are one feed from offline?
- Visual: a full console image (base cell) with the question underneath.

## 2. Gap
- Prior Track 2 work tests one skill on one image (read a chart, trace a cable, count dots).
- Real screens stack traps; the decision is a chain (find the change -> read state -> trace topology -> check redundancy -> scan for pre-existing faults).
- Nobody measured whether visual failure modes compound inside one realistic task.

## 3. The factory
- seed -> scene JSON (hashed first) -> HTML/SVG -> pinned Chromium -> PNG + layout record.
- Answer from data (S1), confirmed by S2 and by reading the drawing back (S3). No model in the answer path.
- 15 checks per task; mutation suite proves each check bites. Diagram from README "How the pipeline works".

## 4. The experiment
- 3 traps: A color-only LED, B no alarm log, C crossing mirrored topology + rear rack view.
- 8 versions of every scene, one answer (show the A0B0C0 and A1B1C1 images side by side).
- Plus dials with breaking points, step probes, text-only oracle, contrast twins, 4 supporting templates.

## 5. Findings {from results}
- 8-cell heatmap for the best and worst model.
- Cost of each trap (main effects with 95% CI); compounding ratio CR(ABC) with CI.
- Step funnel: where the chain breaks. Perception vs reasoning from the text-only oracle.

## 6. Validity and repeatability
- Three solvers agree on every accepted task; S1 == S2 on 1,000 random seeds.
- Byte-identical rebuilds inside the pinned Docker image (host == Docker too); CI regenerates samples.
- Blind human audit {from results/human}; effect-recovery test of the statistics.

## 7. Impact and next steps
- Generator, not a benchmark: unlimited fresh tasks (`mdrs fresh --seed N`, about 6 s).
- RL environment export with exact verifiers; more domains (rail control, telecom NOC) on the same trap engine.
- Finale: photo-mode trap (16 cells), separate multi-image presentation dial, live "Beat the AI".
