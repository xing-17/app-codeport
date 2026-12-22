# Self-contained makefile of a CDK module: its own conda environment, its own runner call

.DEFAULT_GOAL := help
.PHONY: help env install lock test deploy preview diff refresh destroy outputs

# ==== Coordinates ====
APP_ROOT := $(abspath ../../../..)
CODE_SED := s/^  code: *"\{0,1\}\([^" ]*\).*/\1/p

# $(call code_of,<yml file>): the `code:` value of a yml file
code_of = $(shell sed -n '$(CODE_SED)' $(1) | head -1)

P := $(call code_of,../../platform.yml)
M := $(call code_of,module.yml)
A ?=

# UPSTREAM=1 / DOWNSTREAM=1 also run on the modules M depends on / that depend on M
UPSTREAM ?=
DOWNSTREAM ?=
SCOPE = $(if $(UPSTREAM),--upstream) $(if $(DOWNSTREAM),--downstream)

# ==== Environment ====
ENV_FILE := environment.yml
ENV_NAME := $(shell sed -n 's/^name: *//p' $(ENV_FILE) | head -1)
PYTHON_VERSION := 3.12
RUN = conda run --no-capture-output -n $(ENV_NAME)
RUNNER = $(RUN) python -m engine.runner -P "$(P)" -A "$(A)" -M "$(M)"

help:
	@echo "usage: make <env|install|lock|test>   (environment $(ENV_NAME))"
	@echo "       make <deploy|preview|diff|refresh|destroy|outputs> A=<account>   (P=$(P) M=$(M))"

env:
	@if ! conda env list | grep -qE "^$(ENV_NAME)[[:space:]]"; then \
		echo "create env '$(ENV_NAME)'"; \
		conda env create -f $(ENV_FILE); \
	else \
		echo "update env '$(ENV_NAME)'"; \
		conda env update -n $(ENV_NAME) -f $(ENV_FILE); \
	fi
	@echo "env setup OK, activate by 'conda activate $(ENV_NAME)'"

# Python packages come from requirements.txt, the app itself (engine, workspace) from APP_ROOT
install:
	@py=$$($(RUN) python -c "import sys; print(sys.executable)") && \
		uv pip install --python "$$py" -r requirements.txt && \
		uv pip install --python "$$py" --no-deps -e "$(APP_ROOT)"
	@$(RUN) npm ci
	@echo "'dependencies' installed"

# Locks requirements.in together with the dependencies of the app into requirements.txt
lock:
	@uv pip compile requirements.in "$(APP_ROOT)/pyproject.toml" \
		-o requirements.txt --python-version $(PYTHON_VERSION)

test:
	@$(RUN) python -m pytest .

# ==== Stack ====
deploy preview diff refresh destroy:
	@$(RUNNER) $(SCOPE) $@

# SECRETS=1 prints secret outputs in plain text
SECRETS ?=
outputs:
	@$(RUNNER) outputs $(if $(SECRETS),--show-secrets)
