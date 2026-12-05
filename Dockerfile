FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/src

WORKDIR /app

# Install Rust toolchain and system build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    build-essential \
    pkg-config \
    libpq-dev \
    && curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain stable \
    && rm -rf /var/lib/apt/lists/*

ENV PATH="/root/.cargo/bin:${PATH}"

COPY pyproject.toml Cargo.toml Cargo.lock ./
COPY src/rust_core/Cargo.toml src/rust_core/Cargo.toml
COPY src/rust_core/src src/rust_core/src

RUN pip install --no-cache-dir --upgrade pip==26.3 && \
    pip install --no-cache-dir \
    numpy==2.4.6 \
    polars==2.2.0 \
    scipy==1.17.1 \
    openpyxl==3.1.5 \
    fastapi==0.165.1 \
    uvicorn==0.55.0 \
    pydantic==2.14.4 \
    sqlalchemy==2.1.10 \
    psycopg2-binary==2.9.13 \
    pyarrow==26.0.1 \
    httpx==0.29.0 \
    pytest==9.2.0 \
    hypothesis==6.170.28 \
    pytest-benchmark==5.3.1 \
    QuantLib==1.44 \
    ruff==0.17.6 \
    maturin==1.16.0

COPY src ./src
COPY tests ./tests
COPY data ./data
COPY scripts ./scripts
COPY benchmarks ./benchmarks
COPY docs ./docs
COPY Makefile README.md SUBMISSION.md ./

RUN maturin build --release --manifest-path src/rust_core/Cargo.toml && \
    pip install --no-cache-dir target/wheels/*.whl

EXPOSE 8000

CMD ["python", "scripts/run_evaluation.py"]
