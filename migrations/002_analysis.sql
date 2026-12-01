-- Per-run analysis summary (analysis.json) for the /runs/{id}/summary and model profile endpoints.
create table if not exists run_analysis (
  run_id text primary key references runs(id) on delete cascade,
  analysis jsonb not null
);
