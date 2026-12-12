FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/models/hf

WORKDIR /app

# Local speech is needed for phone calls. Build with --build-arg VOICE=false to leave it out.
ARG VOICE=true
COPY requirements.txt requirements-voice.txt ./
RUN if [ "$VOICE" = "true" ]; then pip install --no-cache-dir -r requirements-voice.txt; \
    else pip install --no-cache-dir -r requirements.txt; fi

COPY app ./app

# Run as a non-root user that owns only its data folders
RUN useradd --create-home appuser \
    && mkdir -p /app/chroma_data /app/models \
    && chown -R appuser /app/chroma_data /app/models
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=8)"

# One worker on purpose: the rate limit, notification sender and embedded ChromaDB are per process.
# The port is never published directly, so forwarded headers can only come from Nginx.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
