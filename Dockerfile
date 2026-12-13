FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --fetch-retries=5 --fetch-retry-mintimeout=20000 --fetch-retry-maxtimeout=120000
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg espeak-ng \
    && rm -rf /var/lib/apt/lists/*
COPY backend/requirements.txt ./backend/requirements.txt
RUN python -m pip install --no-cache-dir --retries 10 --timeout 120 -r backend/requirements.txt
COPY --from=frontend /app/frontend/dist /app/static
COPY backend/app ./backend/app
COPY models/piper/ /models/piper/
COPY models/vosk-model-small-te-0.42.LICENSE /models/vosk-model-small-te-0.42.LICENSE
COPY scripts/make_samples.py ./scripts/make_samples.py
RUN --mount=type=bind,source=.,target=/build-context \
    if [ -d /build-context/assets/samples/recorded ]; then \
        mkdir -p /app/assets/samples && \
        cp -R /build-context/assets/samples/recorded /app/assets/samples/ || exit 1; \
    fi && \
    python -m zipfile -e /build-context/models/vosk-model-small-hi-0.22.zip /models && \
    python -m zipfile -e /build-context/models/vosk-model-small-te-0.42.zip /models && \
    python -m zipfile -e /build-context/models/vosk-model-small-en-in-0.4.zip /models && \
    python scripts/make_samples.py
VOLUME ["/data"]
EXPOSE 3000
WORKDIR /app/backend
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3000"]
