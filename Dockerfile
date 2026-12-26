FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONPATH=/app \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.txt requirements.py ./
RUN python requirements.py
ENV OPENBLAS_NUM_THREADS=1

FROM base AS runtime-amd64

FROM base AS runtime-arm64
# Automatic OpenBLAS CPU selection produced incorrect transforms under ARM emulation.
ENV OPENBLAS_CORETYPE=ARMV8

FROM runtime-${TARGETARCH}
COPY src/ ./src/

WORKDIR /work
USER 1000:1000
ENTRYPOINT ["python", "-P", "-m", "src.render"]
CMD ["--help"]
