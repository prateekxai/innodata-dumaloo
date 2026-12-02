# Runbook targets (RUNBOOK.md). Keys come from .env (see .env.example); nothing here stores a secret.
UV ?= uv
DOCKER ?= docker

.PHONY: help doctor pilot final report audit audit-import sync deploy check all-real test lint sim web

help:
	@echo "doctor pilot final report audit audit-import sync deploy check all-real | test lint sim web"

doctor:            ## which keys exist; one tiny image call per provider; updates models.yaml
	$(UV) run mdrs doctor

pilot:             ## pre-registered pilot + automatic calibration rule -> configs/final_run.yaml
	$(UV) run mdrs pilot --yes

final:             ## pre-registered final run, cost-capped by MDRS_MAX_COST_USD, resumes from cache
	$(UV) run mdrs final-run --yes

report:            ## analysis, report.html and the README result tables from result files
	$(UV) run mdrs analyze --results results/final --tasks tasks/final
	$(UV) run mdrs report --results results/final --tasks tasks/final
	$(UV) run mdrs export --format submission --tasks tasks/final
	$(UV) run mdrs readme --fill

audit:             ## writes results/human/audit.html for the blind human audit
	$(UV) run mdrs audit --tasks tasks/final --results results/final

audit-import:      ## usage: make audit-import FILE=~/Downloads/audit_answers.json
	$(UV) run mdrs audit --tasks tasks/final --import $(FILE)
	$(UV) run mdrs readme --fill

sync:              ## mirror files into Neon and R2 (needs DATABASE_URL and R2_*)
	$(UV) run mdrs sync-db --tasks tasks/final --results results/final --r2

deploy:            ## API container and the static site (see RUNBOOK.md step 6)
	bash scripts/deploy.sh

check:             ## submission checks (README headings, format checker, folders, CI, links)
	bash scripts/submission_check.sh

all-real: doctor pilot final report

test:
	$(UV) run pytest tests/unit tests/property tests/mutation tests/e2e -q

lint:
	$(UV) run ruff check . && $(UV) run pyright

sim:               ## the whole pipeline with simulated models (no keys, no cost)
	$(UV) run mdrs pilot --simulate --out out/pilot-sim
	$(UV) run mdrs final-run --simulate --tasks-out out/sim-final --results-out out/sim-final/results
	$(UV) run mdrs analyze --results out/sim-final/results --tasks out/sim-final
	$(UV) run mdrs report --results out/sim-final/results --tasks out/sim-final
	mkdir -p results/simulated
	cp out/pilot-sim/pilot_report.json out/sim-final/summary.json out/sim-final/validation_report.json \
	   out/sim-final/results/analysis.json out/sim-final/results/eval_summary.json out/sim-final/results/run_config.json results/simulated/

web:               ## static showcase from the simulated run (or results/final when it exists)
	$(UV) run mdrs export --format web --tasks out/sim-final --results out/sim-final/results --out web/public/data
	cd web && npm ci && npm run build
