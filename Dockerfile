# Optimised multi-stage Dockerfile for Google Cloud Run
FROM python:3.11-slim AS builder

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.11-slim
WORKDIR /app

# Security: run as non-root user
RUN adduser --disabled-password --gecos '' appuser
COPY --from=builder /install /usr/local
COPY . .
RUN chown -R appuser:appuser /app
USER appuser

# Cloud Run sets PORT env var
ENV PORT=8080
EXPOSE 8080

# Production WSGI server
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "--threads", "4", "--timeout", "120", "app:create_app()"]
