FROM python:3.13-slim

RUN pip install --no-cache-dir uv==0.11.32
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PATH=/srv/.venv/bin:$PATH
WORKDIR /srv

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY . .
RUN useradd --system --no-create-home leoex
USER leoex

EXPOSE 8000
# One process: the answers being written are kept in memory, so that Stop can find them.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
