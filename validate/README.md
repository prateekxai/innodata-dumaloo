# validate/

Entry point for the validation code, in the layout the organizers' format checker expects. The
checks themselves live in `src/mdrs/validators/` (per-task, per-image, group and set checks) and
`src/mdrs/families/datahall/` (solvers S1-S3, pixel probes); see the README's check table.

```bash
uv run python validate/run.py --tasks tasks/final     # = uv run mdrs validate --tasks tasks/final
```
