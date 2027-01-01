# TomEase API. Small enough for a 512 MB server; runs on any Docker host.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    OMP_NUM_THREADS=1 \
    MALLOC_ARENA_MAX=1 \
    MALLOC_TRIM_THRESHOLD_=131072

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY backend/model_files ./model_files
COPY backend/fetch_model.py .
RUN python fetch_model.py && python -m compileall -q app

RUN useradd --create-home tomease && chown -R tomease /app
USER tomease

EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
