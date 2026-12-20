# syntax=docker/dockerfile:1

# Build wheels separately: build tools and source stay out of the runtime image.
FROM python:3.12-slim AS builder
WORKDIR /build
COPY pyproject.toml README.md LICENSE ./
COPY src/ ./src/
RUN python -m pip wheel --no-cache-dir --wheel-dir /wheels .

# A fresh base contains installed runtime wheels and fictional demo inputs only.
FROM python:3.12-slim AS runtime
LABEL org.opencontainers.image.source="https://github.com/piotr-grzechnik-dev/evalforge" \
      org.opencontainers.image.licenses="MIT" \
      org.opencontainers.image.title="evalforge"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    HOME=/tmp

# BuildKit mounts wheels for this step only; runtime installation needs no network.
RUN --network=none --mount=type=bind,from=builder,source=/wheels,target=/wheels \
    python -m pip install --no-cache-dir --no-index --find-links=/wheels evalforge \
    && python -m pip check
RUN groupadd --gid 10001 app \
    && useradd --uid 10001 --gid app --no-create-home --shell /usr/sbin/nologin app \
    && mkdir -p /app /out \
    && chown app:app /out
WORKDIR /app

# Only reusable input fixtures enter the image, not reports or client data.
COPY examples/vectors.yaml examples/responses_a.json examples/responses_b.json \
     examples/a.yaml examples/b.yaml examples/pricing.json ./examples/
USER 10001:10001
ENTRYPOINT ["evalforge"]
CMD ["--help"]
