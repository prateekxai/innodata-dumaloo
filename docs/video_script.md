# Demo video script (3:30)

Record at 1920 x 1080; terminal font 16 pt; browser zoom 125%. Numbers only from `results/`.

| Time | Screen | Narration |
|---|---|---|
| 0:00 | Console image, all traps on | "An AI operations agent hands over a data center shift. One PDU failed. Which servers are down, and which are one cable away from going down? If it misreads this screen, customer services go offline." |
| 0:20 | Base cell next to all-on cell | "We draw every scene eight ways with three traps: a color-only status light, no alarm log, and crossing power paths with racks seen from the rear. The answer never changes, so any drop in accuracy is perception." |
| 0:40 | README pipeline diagram | "Seed, scene data written and hashed first, HTML and SVG rendered by a pinned Chromium. The answer comes from the data by a graph search, and two more solvers confirm it, one by reading the rendered drawing back. No model ever sets an answer." |
| 1:05 | Terminal: `uv run mdrs fresh --seed <judge's number> --model claude-opus-5-5 --yes` | "Pick any seed. In a few seconds we sample a new data center, render it, run fifteen checks and ask the model." (Fallback if offline: `--model mock`.) |
| 1:45 | Truth overlay in the showcase | "Here is the truth: the failed PDU, its paths, the unplugged cables, offline servers in red, at-risk servers in amber." |
| 2:00 | report.html heatmap and main effects | "Across 25 scenes and all models: {base vs all-on accuracy}, the costliest trap is {trap}, and together the traps {compound / do not compound}: CR = {value} [{CI}]." |
| 2:30 | Funnel and perception split | "The chain breaks at {step}; text-only accuracy is {x}, so most failures are perception, not reasoning." |
| 2:50 | CI page, `mdrs rebuild` output | "Everything is reproducible: byte-identical rebuilds in Docker, a mutation suite that proves every check catches its fault, and a blind human audit." |
| 3:15 | Showcase "Beat the AI" | "Try it yourself, then see how the models did. A generator, not a benchmark: unlimited fresh tasks with answers known by construction." |
| 3:30 | End card | Repository URL, team name. |
