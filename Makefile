# Lokální vývoj a spuštění aplikace. Vyžaduje pouze uv (https://docs.astral.sh/uv/);
# uv si sám stáhne správnou verzi Pythonu (.python-version) i všechny balíčky.

PORT ?= 8501
# Pokud existuje soubor .env (např. s GEMINI_API_KEY), načte se při spuštění.
ENV_FILE := $(if $(wildcard .env),--env-file .env,)

.DEFAULT_GOAL := help
.PHONY: help env install run dev test lint format check upgrade requirements vzory clean

help: ## Zobrazí dostupné příkazy
	@awk 'BEGIN {FS = ":.*## "} /^[a-zA-Z_-]+:.*## / {printf "  \033[36mmake %-13s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)

install: ## Nainstaluje Python, závislosti (podle uv.lock) a Chromium pro export do PDF
	uv sync --locked
	@uv run playwright install chromium >/dev/null 2>&1 || \
		echo "⚠️  Chromium pro PDF se nepodařilo nainstalovat – zkuste: uv run playwright install --with-deps chromium"

env: .env ## Vytvoří soubor .env pro API klíč (ze šablony .env.example)

.env:
	cp .env.example .env
	@echo "Vytvořen soubor .env – doplňte do něj GEMINI_API_KEY."

run: install ## Spustí aplikaci na http://localhost:$(PORT)
	uv run $(ENV_FILE) streamlit run app.py --server.port $(PORT)

dev: install ## Spustí aplikaci s automatickým načtením při změně kódu
	uv run $(ENV_FILE) streamlit run app.py --server.port $(PORT) --server.runOnSave true

test: install ## Spustí testy
	uv run pytest -q

lint: install ## Zkontroluje kód (ruff)
	uv run ruff check .
	uv run ruff format --check .

format: install ## Naformátuje kód a opraví, co lze opravit automaticky
	uv run ruff check --fix .
	uv run ruff format .

check: lint test ## Lint + testy

upgrade: ## Aktualizuje závislosti na nejnovější verze (uv.lock) a requirements.txt
	uv lock --upgrade
	uv sync
	$(MAKE) requirements

requirements: ## Vygeneruje requirements.txt z uv.lock (pro Streamlit Cloud apod.)
	uv export --format requirements-txt --no-dev --no-hashes --no-emit-project --quiet -o requirements.txt

vzory: ## Vygeneruje a spustí vzorové notebooky do adresáře vzory/
	uv run --group vzory python scripts/vytvor_vzory.py

clean: ## Smaže virtuální prostředí a mezisoubory
	rm -rf .venv .pytest_cache .ruff_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
