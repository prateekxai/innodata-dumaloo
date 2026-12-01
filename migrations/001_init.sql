-- MDRS DataHall showcase schema (architecture.md 13.2). Neon is a mirror of the files in the
-- repository; it is filled only by `mdrs sync-db` (rules.md 13.1). The API writes human_answers only.
create table if not exists runs (
  id text primary key,
  created_at timestamptz default now(),
  git_sha text,
  generator_version text,
  simulated boolean not null default true,
  config jsonb
);
create table if not exists scenes (
  id text primary key,
  run_id text references runs(id) on delete cascade,
  seed bigint,
  scene_hash text,
  scene jsonb
);
create table if not exists tasks (
  id text primary key,
  run_id text references runs(id) on delete cascade,
  scene_id text references scenes(id) on delete cascade,
  template text,
  cell text,
  level text,
  variant jsonb,
  question text,
  answer jsonb,
  image_keys text[],
  validation jsonb
);
create table if not exists models (
  id text primary key,
  provider text,
  model_string text,
  settings jsonb
);
create table if not exists responses (
  id bigserial primary key,
  task_id text references tasks(id) on delete cascade,
  model_id text references models(id),
  condition text,
  raw text,
  parsed jsonb,
  finish_reason text,
  error text,
  latency_ms int,
  cost_usd numeric,
  created_at timestamptz default now(),
  unique (task_id, model_id, condition)
);
create table if not exists scores (
  response_id bigint primary key references responses(id) on delete cascade,
  correct boolean,
  error_label text,
  details jsonb
);
create table if not exists human_answers (
  id bigserial primary key,
  task_id text references tasks(id) on delete cascade,
  session_id text not null,
  answer jsonb not null,
  correct boolean,
  time_ms int,
  created_at timestamptz default now()
);
create index if not exists tasks_run_template_cell on tasks (run_id, template, cell);
create index if not exists responses_model on responses (model_id, condition);
create index if not exists human_answers_task on human_answers (task_id);
