FROM node:22-bookworm-slim AS frontend
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HF_HOME=/cache/huggingface REELKOSHA_DATA=/data
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 10001 rk && mkdir /data /cache && chown -R rk:rk /data /cache
COPY requirements*.txt ./
RUN pip install --no-cache-dir -r requirements-speech.txt
COPY --from=frontend /ui/dist ./frontend/dist
COPY reelkosha ./reelkosha
COPY samples ./samples
COPY tools ./tools
USER rk
EXPOSE 8741
CMD ["sh","-c","python -m reelkosha.models && python -m reelkosha.clip && exec python -m uvicorn reelkosha.app:app --host 0.0.0.0 --port 8741"]
