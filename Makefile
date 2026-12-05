PYTHON ?= python
VENV_PYTHON ?= .venv/bin/python

.PHONY: run test benchmark lint format clean build-rust

run:
	$(PYTHON) scripts/run_evaluation.py

test:
	$(PYTHON) -m pytest tests/unit tests/integration tests/property tests/regression tests/adversarial -v

benchmark:
	$(PYTHON) benchmarks/benchmark_pricing.py
	$(PYTHON) benchmarks/benchmark_batch.py

lint:
	$(PYTHON) -m ruff check src tests scripts benchmarks

format:
	$(PYTHON) -m ruff format src tests scripts benchmarks

build-rust:
	$(PYTHON) -m maturin develop --release

clean:
	rm -rf .pytest_cache .ruff_cache target dist build *.egg-info
	find . -type d -name "__pycache__" -exec rm -rf {} +
