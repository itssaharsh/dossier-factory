FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8080 DOSSIER_DATA_DIR=/var/lib/dossier \
    MALLOC_ARENA_MAX=2 MALLOC_MMAP_THRESHOLD_=131072
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir -p /var/lib/dossier
COPY dossier/ dossier/
EXPOSE 8080
CMD ["python", "-m", "dossier.app"]
