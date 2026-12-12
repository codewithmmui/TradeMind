FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/data/trademind.db \
    PORT=8000

WORKDIR /app
COPY LICENSE pyproject.toml ./
COPY app/ app/
COPY sample_data/ sample_data/
RUN python -m pip install --no-cache-dir . \
    && groupadd --gid 10001 trademind \
    && useradd --uid 10001 --gid 10001 trademind \
    && install -d -o trademind -g trademind /data

USER 10001:10001
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\" --workers 1 --log-level info --no-access-log"]
