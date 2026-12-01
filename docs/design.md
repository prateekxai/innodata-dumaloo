# Design: MDRS DataHall

Version 1.0, 1 December 2026. Owners: B (visual), A (scene and solvers), C (prompts and scoring), D (templates, showcase, story).

This document specifies the domain model, scene sampling, visual language, components, traps, dials, question templates, prompts, scoring, error taxonomy, report and showcase design. Implementation structure is in `architecture.md`; constraints are in `rules.md`.

---

## 1. Design goals

1. **Realistic enough to matter:** an operator would recognise the console, racks and power paths.
2. **Fair to a careful human:** every answer is visible, unique and legible at the rendered resolution, after provider resizing.
3. **Hard for the right reason:** difficulty comes from perception traps and multi-step reasoning, not from ambiguity or tiny text.
4. **Answer-invariant traps:** traps change only presentation.
5. **Traceable:** every element a question depends on has a stable `data-id` and a known position.

---

## 2. Domain model

### 2.1 Entities

| Entity | ID format | Notes |
|---|---|---|
| Site | free text, fictional | Example: "Northgate DC 2", "Hall B" |
| UPS | `UPS-A`, `UPS-B` | Feed A and Feed B sources; never fail in the hero template |
| PDU | `PDU-A1` to `PDU-A6`, `PDU-B1` to `PDU-B6` | Each PDU serves 2 to 4 racks on its feed; 24 outlets |
| Rack | `R01` to `R20` | 42U by default |
| Server | `R03-S12` (rack, U position) | Two PSUs |
| PSU | `PSU1` (feed A), `PSU2` (feed B) | Each connects to one outlet on one PDU |
| Outlet | `PDU-B2:07` | Two-digit outlet number |
| Cable | `cable:R03-S12:PSU2` | Plugged or unplugged |

### 2.2 Relationships

- Every rack is served by exactly one A-side PDU and one B-side PDU.
- Every server's PSU1 connects to its rack's A-side PDU, PSU2 to its B-side PDU.
- A PSU is live at time t if its cable is plugged, its PDU is `OK`, and that PDU's UPS is `OK`.
- Server state at t1: `offline` if 0 live PSUs; `at_risk` if exactly 1 live PSU; `healthy` if 2.

### 2.3 Device states

`OK`, `WARNING`, `FAILED`, `OFF`. Only PDUs change to `FAILED` in the hero template. `WARNING` appears only as a distractor on non-power devices (for example a network switch tile) and never on a PDU.

---

## 3. Scene sampling

### 3.1 Procedure

1. Sample `racks` and `servers_per_rack` from the dial level.
2. Group racks into PDU service groups of 2 to 4 racks per feed, so PDU counts are `ceil(racks / group_size)` per feed.
3. Place servers at distinct U positions in each rack, leaving realistic gaps.
4. Wire PSUs to outlets on the rack's PDUs, with outlet numbers unique per PDU.
5. Choose the failing PDU uniformly from all PDUs (A or B side).
6. Place hidden faults (`hidden_faults` dial): unplug exactly one PSU on selected servers:
   - Some on servers fed by the failing PDU, on the other feed: these become **offline**.
   - Some on servers not fed by the failing PDU: these become **at risk** for a pre-existing reason (decoys that require scanning every rack).
   - Never unplug both PSUs of a server.
7. Create distractor changes on non-status elements: inlet temperatures, PDU load percentages, clock text, network throughput figures.
8. Compute the answer with S1; reject degenerate scenes.

### 3.2 Answer constraints

| Constraint | Value |
|---|---|
| `offline` set size | 0 to 3; empty in at most 30% of tasks |
| `at_risk` set size | 2 to 12 |
| Any single server id across all answers | at most 10% |
| Any answer-set size | at most 40% of tasks |

### 3.3 Definition used in questions

At 16:00, **offline** means a server with no live power feed; **at risk** means a server running on exactly one live feed, whatever the reason. This includes servers that already had one cable unplugged before the shift.

---

## 4. Canvas and layout

### 4.1 Composite canvas

- Size: 1560 x 1100 px at device scale factor 1. The long edge must not exceed the smallest provider limit recorded in `models.yaml` (some providers downscale images above roughly 1,568 px on the long edge; verify per provider in Phase 0).
- Background: light neutral console background from the palette.

### 4.2 Regions

| Region | Position (x, y, w, h) | Content |
|---|---|---|
| Header | 0, 0, 1560, 56 | Fictional site name, hall, "Shift handover view", legend |
| Snapshot t0 | 0, 56, 780, 300 | Status panel at 08:00 |
| Snapshot t1 | 780, 56, 780, 300 | Status panel at 16:00 |
| Topology | 0, 356, 780, 620 | Power paths UPS to PDU to racks |
| Racks | 780, 356, 780, 620 | Rack rear views for all racks in a grid |
| Footer | 0, 976, 1560, 124 | Alarm log (trap B off) or readings strip (trap B on) |

Exact coordinates are produced by CSS grid; the table is the target layout.

---

## 5. Visual language

### 5.1 Palette

| Token | Hex | Use |
|---|---|---|
| `bg` | #F4F5F7 | Console background |
| `panel` | #FFFFFF | Panel background |
| `border` | #C9CDD4 | Panel borders |
| `text` | #1F2328 | Primary text |
| `text-muted` | #5B6270 | Secondary text |
| `ok` | #2E9E5B | OK state |
| `warning` | #D99A1E | WARNING state |
| `failed` | #D63B3B | FAILED state |
| `off` | #8A8F98 | OFF state |
| `feed-a` | #2F6FDB | Feed A paths and cables |
| `feed-b` | #8A4FD6 | Feed B paths and cables |

Contrast: text at least 4.5:1 against its background; LEDs at least 3:1.

### 5.2 Typography

- Inter (SIL Open Font License) for UI text; JetBrains Mono (SIL Open Font License) for IDs and readings.
- Minimum sizes: 9 px for any text a question depends on; 11 px for panel titles.

### 5.3 Status encoding

| Trap A | Encoding |
|---|---|
| Off | Tile with state text ("OK", "FAILED"), an icon, and a colored border |
| On | Same tile without text or icon: a single LED circle of `led_px` diameter in the state color |

---

## 6. Components

### 6.1 Status panel (`status_panel.svg.j2`)

- Tiles for UPS-A, UPS-B, every PDU, 2 to 4 network switches (distractors), and readings (PDU load %, inlet temperatures).
- Tile order: UPS row, then PDUs sorted by ID, then switches.
- `data-id`s: `status:<device>@t0`, `status:<device>@t1`, `led:<device>@t1`, `badge:<device>@t1`, `reading:<id>@t1`.

### 6.2 Alarm log (`alarm_log.html.j2`)

- Trap B off: a table with time, device, transition and an "Acknowledge" button per row (used by S3 click template). The failure event appears among 2 to 5 benign informational entries.
- Trap B on: the log is replaced by a readings strip; no event mentions the failure.
- `data-id`s: `log:event:<n>`, `ack:<device>`.

### 6.3 Topology diagram (`topology.svg.j2`)

- Layers: UPS row, PDU row, rack row. Edges: UPS to PDU, PDU to rack.
- Trap C off: orthogonal edges, no crossings, PDUs and racks ordered as in the status panel.
- Trap C on: PDU order mirrored relative to the status panel; edges routed by a crossing planner to produce exactly `crossings` crossings, each at 30 degrees or more, with at least 6 px between parallel segments.
- Failed PDU is not marked differently in the topology (state comes from the status panel), so the model must link the two views.
- `data-id`s: `topo:node:<id>`, `topo:edge:<from>-><to>`.

### 6.4 Rack view (`rack_view.svg.j2`)

- Each rack drawn as a 42U frame with servers at their U positions, two PSU sockets per server, and vertical PDU strips on both sides with numbered outlets.
- Cables drawn from PSU sockets to outlets, colored by feed.
- Unplugged cable: the plug is drawn hanging at least 10 px away from the socket, and the socket is drawn empty (outline only). The gap must be at least 6 px after provider resize.
- Trap C off ("logical view"): PSU1 (A) on the left, PSU2 (B) on the right, A strip on the left, with labels "A" and "B".
- Trap C on ("true rear view"): the drawing is the physical rear, so PSU and strip positions are mirrored (A on the right). Labels stay legible but feed letters are smaller (still at least 9 px).
- `data-id`s: `rack:<rack>`, `server:<server>`, `psu:<server>:<PSU>`, `cable:<server>:<PSU>`, `outlet:<pdu>:<nn>`, `label:<server>`.

### 6.5 Trend chart (`trend_chart.svg.j2`, used by S1)

- Line or bar chart of PDU load or inlet temperature between 08:00 and 16:00.
- Honest version: y-axis starts at 0. Deceptive version: y-axis starts at a truncated baseline (dial `truncation`, 30% to 90% of the minimum value), or uses a second y-axis.
- Every tick label is a `data-id` element for OCR and pixel reading.

---

## 7. Traps

| Trap | Off | On | Invariant guaranteed |
|---|---|---|---|
| A: state cue | Text, icon and colored border | Color-only LED of `led_px` | Same device states |
| B: change evidence | Alarm log lists the failure | No log; compare t0 and t1 snapshots; distractor changes present in both cases | Same events and states |
| C: topology and orientation | Clean, ordered topology; logical rack view | Crossings and mirrored order; true rear rack view | Same connections and plug states |

Variant order: `A0B0C0, A1B0C0, A0B1C0, A0B0C1, A1B1C0, A1B0C1, A0B1C1, A1B1C1`.

---

## 8. Dials and difficulty levels

| Dial | L0 | L1 | L2 | L3 | L4 |
|---|---|---|---|---|---|
| `racks` | 4 | 6 | 8 | 12 | 20 |
| `servers_per_rack` | 10 | 14 | 18 | 26 | 40 |
| `crossings` (trap C on) | 0 | 6 | 12 | 20 | 30 |
| `led_px` (trap A on) | 16 | 12 | 10 | 8 | 6 |
| `distractors` | 0 | 4 | 8 | 12 | 20 |
| `hidden_faults` | 0 | 1 | 2 | 3 | 3 |

Calibration: Plot Twist observed cable tracing breaking around 24 to 32 cables, so L3 and L4 crossings bracket that region. The pilot uses L2; the final level is fixed at G1 and recorded.

High dial levels must still pass every legibility and fairness check. If a level cannot, reduce `servers_per_rack` for that level and record it.

---

## 9. Question templates

### 9.1 Hero: `hero_pdu_failure`

**Question:**
"This image shows a data center shift handover: the status panel at 08:00 (left) and at 16:00 (right), the power topology, and the rear view of every rack. During the shift, one PDU failed. At 16:00, which servers have no live power feed (offline), and which servers are running on exactly one live power feed (at risk)? Include servers that were already on one feed before the shift. Answer only with JSON in exactly this format: {"offline": ["R99-S01"], "at_risk": ["R98-S02", "R97-S03"]}"

**Answer type:** `set_pair`. **Scoring:** correct only if both sets match exactly. Diagnostics: per-set Jaccard, missing and extra ids.

**Trace:** device changed; its state; servers it feeds; per server, other feed status; final classification.

### 9.2 Step probes

| Probe | Question | Answer |
|---|---|---|
| P1 | "Which power device changed state between 08:00 and 16:00? Answer with its ID only, in JSON: {"device": "PDU-X9"}" | Device id |
| P2 | "What is the state of <device> at 16:00? Answer in JSON: {"state": "OK"}" | State |
| P3 | "Which servers draw power from <device>? Answer in JSON: {"servers": ["R99-S01"]}" | Set |
| P4 | "Which servers in the hall have a power cable that is not plugged in? Answer in JSON: {"servers": ["R99-S01"]}" | Set (hidden faults) |

Probes name the device where needed, so each probe isolates one step.

### 9.3 S1: deceptive trend chart

"By what factor did the load on PDU-A3 change between 08:00 and 16:00? Answer in JSON: {"factor": 1.0}". Answer: `load_t1 / load_t0`, tolerance plus or minus 0.05. Extra field computed: the naive pixel-height ratio, used to label "impression capture" errors.

### 9.4 S2: counterfactual count

A server drawn with 1, 3 or 4 PSUs instead of 2, or a PDU strip with 20 or 22 outlets instead of 24. "How many power supplies does server R07-S03 have? Answer in JSON: {"count": 0}". Metric: share of wrong answers equal to the typical value (2 or 24).

### 9.5 S3: click grounding

"Give the pixel coordinates (x, y) of the Acknowledge button for the alarm on PDU-B2. Answer in JSON: {"x": 0, "y": 0}". Correct if the point lies inside the button's layout box. Requires trap B off (log visible).

### 9.6 S4: action verification

Two rack rear views (before and after a technician action). "Which cable did the technician change, and is server R05-S09 now on two live feeds? Answer in JSON: {"cable": "R99-S01:PSU1", "two_feeds": true}".

---

## 10. Text-only oracle format

A plain, structured text containing exactly the information visible in the image, and nothing more:

```
Site: Northgate DC 2, Hall B
Status at 08:00: UPS-A OK; UPS-B OK; PDU-A1 OK; ... PDU-B2 OK; ...
Status at 16:00: UPS-A OK; UPS-B OK; PDU-A1 OK; ... PDU-B2 FAILED; ...
Power topology: UPS-A feeds PDU-A1, PDU-A2; UPS-B feeds PDU-B1, PDU-B2; PDU-A1 serves racks R01, R02; ...
Rack R03: server R03-S12 PSU1 (feed A) -> PDU-A1 outlet 07: unplugged; PSU2 (feed B) -> PDU-B2 outlet 07: plugged; ...
Readings at 16:00: R03 inlet 26.3 C; ...
```

It never states which servers are offline or at risk.

---

## 11. Prompts

**System prompt (all models):** "You are an operations assistant reviewing a data center console image. Answer only from what is shown. Reply with JSON only, matching the requested format exactly."

**User message:** image first, then the question. No few-shot examples. Prior work found that adding a couple of worked examples did not improve accuracy on visual tracing tasks.

---

## 12. Error taxonomy (hero)

| Label | Rule |
|---|---|
| `wrong_device` | Answer implies a device other than the failed PDU (detected from the answered sets matching another PDU's fed servers) |
| `missed_change` | Answer sets are consistent with no failure |
| `state_misread` | Probe P2 wrong while P1 correct |
| `topology_extra` / `topology_missing` | Affected-server set has extra or missing ids versus truth |
| `redundancy_error` | A server classified offline instead of at risk, or the reverse |
| `hidden_fault_miss` | A pre-existing single-feed server missing from `at_risk` |
| `format_error` | Unparseable or schema-violating reply |
| `api_failure`, `truncated` | Excluded from accuracy |

---

## 13. Truth overlays

For audit and showcase only (never shown to models): the failed PDU circled, its edges and cables highlighted, unplugged sockets circled, offline servers outlined in red, at-risk servers outlined in amber.

---

## 14. Report design (`report.html`)

1. Headline: one sentence per finding with confidence intervals.
2. Per-model 8-cell heatmap (accuracy with Wilson intervals).
3. Main effect bars per trap per model.
4. Compounding forest plot (ratio with bootstrap interval; reference line at 1).
5. Step funnel per model.
6. Perception versus reasoning split (image versus text-only).
7. Breaking-point curves per dial.
8. Error taxonomy stacked bars.
9. Example gallery: image, question, truth overlay, each model's answer.
10. Methods, validation table, reuse and limitations.

---

## 15. Showcase design

- **Overview:** the headline, the 8-cell heatmap for the best and worst model, a 30-second explainer.
- **Explorer:** filters (model, cell, template, dial level, correct or wrong); thumbnails.
- **Task page:** image (zoomable), question, reference answer (toggle), truth overlay (toggle), all model replies with error labels.
- **Model profile ("Deception Susceptibility Profile"):** main effects, compounding ratio, funnel, breaking points, top error types.
- **Beat the AI:** a random all-on task; the visitor answers; then sees the truth and model answers; answers stored anonymously.

---

## 16. Story, slides and video

### Slides (7)

1. Problem: AI operations agents read consoles; one misread can cause an outage.
2. Gap: prior work tests skills in isolation; real screens stack traps.
3. Factory: pipeline diagram; data first; three solvers; browser as answer key.
4. Experiment: 3 traps, 8 versions, same answer.
5. Findings: heatmap, compounding, funnel.
6. Validity and repeatability: checks, mutation tests, audit, Docker.
7. Impact and next steps: RL export, more domains, finale plan.

### Demo video (3 to 4 minutes)

0:00 problem and story; 0:30 pipeline; 1:15 live `mdrs fresh --seed`; 2:15 findings; 3:00 validity and reproduction; 3:30 close.
