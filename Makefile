.PHONY: setup db-up db-down seed run test eval plans

PYTHON := .venv/Scripts/python.exe
PIP := .venv/Scripts/pip.exe

setup:
	python -m venv .venv
	$(PIP) install --upgrade pip
	$(PIP) install -r requirements.txt

db-up:
	docker compose up -d

db-down:
	docker compose down

seed:
	$(PYTHON) scripts/generate_data.py
	$(PYTHON) scripts/split_data.py
	$(PYTHON) scripts/load_db.py

run:
	$(PYTHON) -m uvicorn src.api:app --host 0.0.0.0 --port 8000 --reload

test:
	$(PYTHON) -m pytest -v

eval:
	$(PYTHON) scripts/evaluate.py

plans:
	$(PYTHON) scripts/run_query_plans.py
