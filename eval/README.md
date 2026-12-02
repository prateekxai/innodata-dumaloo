# eval/

Entry point for the evaluation code, in the layout the organizers' format checker expects. The
harness lives in `src/mdrs/evaluation/` (prompts, strict JSON parser, typed scoring and error
taxonomy, reply cache, retries, cost cap, provider clients, mock and simulated models).

```bash
uv run python eval/run.py --tasks tasks/final --models claude-opus-5-5 --yes   # = uv run mdrs eval ...
```
