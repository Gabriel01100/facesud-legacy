FROM python:3.12.11-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml ./
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations
# FFmpeg validates and remuxes uploaded MP4/MOV files without transcoding.
RUN apt-get update \
    && apt-get install -y --no-install-recommends 'ffmpeg=7:5.1.*' \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir . \
    && groupadd --system app \
    && useradd --system --gid app --home-dir /app --no-create-home app \
    && mkdir -p /var/lib/facesud/media \
    && chown -R app:app /app /var/lib/facesud \
    && chmod 700 /var/lib/facesud/media
USER app:app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
