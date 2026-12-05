PYTHON ?= python
MATURIN ?= $(PYTHON) -m maturin

.PHONY: run run-python test benchmark lint format clean build-rust api frontend

# Builds the Rust core (incrementally) and runs the end-to-end evaluation.
run: build-rust
	$(PYTHON) scripts/run_evaluation.py

# Runs the evaluation with whatever backend is importable (pure Python is fine).
run-python:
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
	$(MATURIN) develop --release

api:
	$(PYTHON) -m uvicorn bond_engine.api.app:app --host 0.0.0.0 --port 8000

frontend:
	cd frontend && npm run dev

clean:
	rm -rf .pytest_cache .ruff_cache target dist build *.egg-info
	find . -type d -name "__pycache__" -exec rm -rf {} +
