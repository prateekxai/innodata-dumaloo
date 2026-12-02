# Progress

One line per completed task (task IDs from docs/phases.md) with the commit that completed it.
Tasks that need keys, money or a person are listed in HUMAN_TODO.md and RUNBOOK.md.

| Task | Done | Commit |
|---|---|---|
| P0-L1 written permission | not required (owner allowed use); attribution kept | - |
| P0-L3 repository, vendored vtf, restructure | yes | 57f004d |
| P0-A1 vtf runs, its tests pass (65 passed, 1 OCR skip locally) | yes | 57f004d |
| P0-A3 schema, hashing, seeds | yes | 16af3b1 |
| P0-B1 determinism spike (host and Docker), P0-B2 layout extraction, P0-B3 fonts | yes | 16af3b1, 5afbd81 |
| P0-A2 vtf interface notes; P0-A4 schema v1.0 frozen | yes | docs commit |
| P0-D1 README skeleton, slide outline; P0-D2 static frontend build | yes | docs/web commits |
| P1-A1 sampler, P1-A2 timeline, P1-A3 S1/S2 + degenerate rejection | yes | 092e286 |
| P1-B1 console, status panel, alarm log, composite; P1-B2 topology, rack views | yes | 092e286 |
| P1-A4 S1 == S2 on 1,000 seeds (property test) | yes | 5afbd81 |
| P1-A5 schema, data_first, answer_not_in_question checks | yes | 8dddaaa |
| P1-B3 renderer + layout + vtf adapter; vtf grounding running | yes | 8dddaaa |
| P1-C1 evaluation runner, parser, cache, retries, clients, mock and sim models | yes | 8dddaaa |
| P2-A1 S3 solver from layout and pixels | yes | 8dddaaa |
| P2-A2 validators (render_matches_data, crossings, change_visibility, invariance, contrast, legibility_after_resize, answer_balance, dedup, OCR, determinism) | yes | 8dddaaa |
| P2-A3 mutation suite (every rules.md 7.4 mutation caught) | yes | 5afbd81 |
| P2-B1 trap C crossing planner (>= 30 degrees, >= 6 px); 8 variants in fixed order | yes | 092e286 |
| P2-B2 dials L0-L4, sweep mode | yes | 5afbd81 |
| P2-B3 contrast twins (refuse non-flipping edits) | yes | 5afbd81 |
| P2-B4 truth overlays | yes | 5d7369f |
| P2-C1 text oracle; P2-C2 probes P1-P4, contrast condition | yes | 8dddaaa, 5afbd81 |
| P2-C3 error taxonomy and analysis skeleton | yes | 5d7369f |
| P2-D1 S1 chart; P2-D2 S3 click | yes | f842fe2 |
| P2-A4 mdrs rebuild with fingerprints | yes | 5afbd81 |
| P2-L1 pre-registration (docs/memory.md D-019) | yes | docs commit |
| P3-C3 analysis (Wilson, bootstrap, CR, GEE, funnel, perception, breaking, errors) + effect-recovery test | yes | 5d7369f |
| P3-B2 S2 counterfactual and S4 action verification | yes | f842fe2 |
| P3-D1 report.html (SIMULATED watermark); P3-D2 mdrs readme --fill | yes | 5d7369f, be341a2 |
| Runbook: doctor, pilot (calibration rule), final-run (cost cap, resume) | yes | be341a2 |
| P4-D1 audit tooling (blind page, import, hand_check.md) | yes | be341a2 |
| Exports: RL, submission view, web JSON; sync-db and migrations | yes | be341a2 |
