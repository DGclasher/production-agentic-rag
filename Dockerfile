FROM python:3.12-slim

WORKDIR /app

RUN pip install --upgrade pip
RUN pip install uv

COPY pyproject.toml .
COPY uv.lock* .

RUN uv sync --frozen --no-dev

COPY . /app/

# RUN useradd --create-home --shell /bin/bash appuser
# RUN chown -R appuser:appuser /app
# USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000" ]
