.PHONY: check lint test venv
# Tests run in a project venv built from pyproject.toml (runtime deps + the PEP 735 "dev" group), never the host Python:
# the host lacked psycopg_pool and qrcode, so 1 test failed and 3 test files did not even collect (2026-11-27).
VENV := .venv
PY := $(VENV)/bin/python

$(PY): pyproject.toml
	python3 -m venv $(VENV)
	$(PY) -m pip -q install -e .
	$(PY) -c "import tomllib,subprocess,sys; g=tomllib.load(open('pyproject.toml','rb'))['dependency-groups']['dev']; subprocess.check_call([sys.executable,'-m','pip','-q','install',*g])"
	touch $(PY)

venv: $(PY)

lint: $(PY)
	$(VENV)/bin/ruff check . && $(VENV)/bin/ruff format --check .

test: $(PY)
	PYTHONPATH=src $(PY) -m pytest -q

check: lint test
