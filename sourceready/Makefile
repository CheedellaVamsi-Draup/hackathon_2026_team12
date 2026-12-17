# Python 3.12 because the newest Pythons may not have wheels for every package yet.
PYTHON ?= python3.12

.PHONY: setup backend frontend check test-ai aws-keys trino summary

setup:
	$(PYTHON) -m venv backend/.venv
	backend/.venv/bin/python -m pip install -q -r backend/requirements.txt
	cd frontend && npm install --no-fund --no-audit

# API on http://localhost:8000 (interactive docs at /docs)
backend:
	cd backend && .venv/bin/uvicorn app.main:app --reload --timeout-graceful-shutdown 3 --port 8000

# UI on http://localhost:5173, proxies /api to the backend
frontend:
	cd frontend && npm run dev

# Compares the Texas mapping with the one made by hand, and checks harvestability on made-up sites
check:
	cd backend && .venv/bin/python -m tests.run_tdlr
	cd backend && .venv/bin/python -m tests.run_harvest
	cd backend && .venv/bin/python -m tests.run_ai_mapping
	cd backend && .venv/bin/python -m tests.run_ladder
	cd backend && MAPPING_USE_JEV=0 .venv/bin/python -m tests.run_page_cache
	cd backend && .venv/bin/python -m tests.run_value
	cd backend && .venv/bin/python -m tests.run_gaps
	cd backend && .venv/bin/python -m tests.run_agents

# One real AI call on invented data; says what is missing first
test-ai:
	cd backend && .venv/bin/python -m tests.live_ai

# Copy the Jenkins email, or save its attachment to Downloads, first. Saves the AWS keys in backend/.env (macOS)
aws-keys:
	@pbpaste | $(PYTHON) backend/tools/save_aws_keys.py

# Opens the connection to Draup's data, for a live value addition check. Keep it running
trino:
	@$(PYTHON) backend/tools/trino_tunnel.py

# Counts Draup's profiles per place and kind of work, for step 4. Needs `make trino` open. Run it about once a month
summary:
	cd backend && .venv/bin/python -m app.value.summary
