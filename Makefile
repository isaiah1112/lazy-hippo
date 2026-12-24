UV_PATH := $(shell which uv 2>/dev/null)
UV_INSTALL := 1
PYTHON ?= python3

.PHONY: help
help:
	@echo "Usage: make <target> [option]"
	@echo "\nTargets:"
	@echo "  install [UV_INSTALL=0] [PYTHON=python3.15]    Install project (PYTHON applies when UV_INSTALL=0)"
	@echo "  lint    Run Ruff formatting/linting and ty type-checking"
	@echo "  test    Run unittests for project"
	@echo "  coverage    Generate html coverage report"

# Install UV if it is not installed
.PHONY: uv-init
init:
	@if [ -z "$(UV_PATH)" ]; then curl -LsSf https://astral.sh/uv/install.sh | sh; fi

.PHONY: install
install:
	@if [ $(UV_INSTALL) -eq 1 ]; then\
		$(MAKE) uv-init && uv sync && echo "Please run the following to activate the virtualenv:\n source .venv/bin/activate";\
	else\
		$(PYTHON) -m pip install -U .;\
	fi

.PHONY: lint
lint: uv-init
	@uv run --group test ruff format --check lazy_hippo.py .github/scripts/check_dist_version.py
	@uv run --group test ruff check lazy_hippo.py .github/scripts/check_dist_version.py
	@uv run --group test ty check lazy_hippo.py

.PHONY: test
test: uv-init
	@uv run --group test coverage run -m pytest

.PHONY: coverage
coverage: test
	@uv run --group test coverage html