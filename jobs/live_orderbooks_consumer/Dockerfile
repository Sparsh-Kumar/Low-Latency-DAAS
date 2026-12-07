FROM python:3.12-slim

# Use the official uv binary image so the build does not depend on PyPI having
# a reachable package index for installing uv with pip.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /home/source

# Downloads can be slow under linux/amd64 emulation; allow longer reads and retries.
ENV UV_HTTP_TIMEOUT=300 \
    UV_HTTP_RETRIES=5

RUN useradd --create-home appuser

COPY libs ./libs

COPY jobs/live_orderbooks_consumer/pyproject.toml ./jobs/live_orderbooks_consumer/pyproject.toml
COPY jobs/live_orderbooks_consumer/uv.lock ./jobs/live_orderbooks_consumer/uv.lock

RUN uv sync \
    --project jobs/live_orderbooks_consumer \
    --locked \
    --no-dev \
    --no-cache

COPY jobs/live_orderbooks_consumer ./jobs/live_orderbooks_consumer

ENV VIRTUAL_ENV=/home/source/jobs/live_orderbooks_consumer/.venv
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

RUN chown -R appuser:appuser /home/source

USER appuser

CMD ["python", "-m", "jobs.live_orderbooks_consumer.consumer.job"]
