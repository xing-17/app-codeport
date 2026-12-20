# Makefile for app-dlcloud (AWS resource management)

.PHONY: env install upgrade clean test lint bootstrap deploy preview refresh destroy outputs

# ==== Stack coordinates ====
# Stack of a module: make deploy P=dl A=prod M=storage
# P, A, M are the codes in platform.yml, account.yml and module.yml;
# modules/*/makefile uses the same names.
# Resolution of the codes lives in engine/runner; the engine call itself in engine/pulumi or engine/cdk
P ?=
A ?=
M ?=

# UPSTREAM=1 / DOWNSTREAM=1 also run on the modules M depends on / that depend on M
# (deploy, destroy, preview, refresh)
UPSTREAM ?=
DOWNSTREAM ?=
RUNNER = uv run python -m engine.runner -P "$(P)" -A "$(A)" -M "$(M)"
SCOPE = $(if $(UPSTREAM),--upstream) $(if $(DOWNSTREAM),--downstream)

# ==== Python environment ====
PIP_SEED = @uv pip install --python .venv/bin/python pip

env:
	@echo "syncing .venv (pyproject.toml + uv.lock) ..."
	@command -v uv >/dev/null 2>&1 || curl -LsSf https://astral.sh/uv/install.sh | sh
	@uv sync
	$(PIP_SEED)
	@echo "env setup OK ✅"
	@echo "run with 'uv run <cmd>' or activate by 'source .venv/bin/activate'"

install:
	@echo "installing (uv.lock) ..."
	@uv sync --frozen
	$(PIP_SEED)
	@echo "'dependencies' installed ✅"

upgrade:
	@echo "upgrading (pyproject.toml) ..."
	@uv lock --upgrade
	@uv sync
	$(PIP_SEED)
	@echo "'dependencies' upgraded ✅"

# ==== Quality & cleanup ====
clean:
	@rm -rf build dist *.egg-info
	@find . -path ./.venv -prune -o -type d \( -name "__pycache__" -o -name ".pytest_cache" -o -name ".ruff_cache" -o -name ".mypy_cache" -o -name ".benchmarks" \) -prune -exec rm -rf {} +
	@find . -path ./.venv -prune -o -type f \( -name ".DS_Store" -o -name "*.pyc" -o -name "*.pyo" \) -delete
	@echo "build artifacts and caches cleaned ✅"

# T narrows the test run to a path: make test T=platforms/datalake/modules/storage
T ?=
test:
	@uv run pytest $(T)

lint:
	@uv run ruff format .
	@uv run ruff check . --fix
	@uv run ruff check .
	@echo "lint checked ✅"

# ==== Pulumi ====
# Account level, once per account before first deploy: make bootstrap P=dl A=prod
# Credentials come from the AWS chain, e.g. AWS_PROFILE=<profile>
bootstrap:
	@echo "bootstrap $(P)-$(A)"
	@url=$$(uv run python -m engine.pulumi.bootstrap -P "$(P)" -A "$(A)") && pulumi login "$$url"

deploy:
	@$(RUNNER) $(SCOPE) up

preview refresh destroy:
	@$(RUNNER) $(SCOPE) $@

# SECRETS=1 prints secret outputs in plain text: make outputs P=dl A=prod M=storage SECRETS=1
SECRETS ?=
outputs:
	@echo "stack outputs for $(P)-$(A)-$(M)"
	@$(RUNNER) stack output $(if $(SECRETS),--show-secrets)
