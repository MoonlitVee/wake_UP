FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    WAKE_DB_PATH=/data/wake.sqlite3 \
    MCP_HOST=0.0.0.0 \
    MCP_PORT=8000

WORKDIR /app/wake_UP
COPY . /app/wake_UP
RUN pip install --no-cache-dir /app/wake_UP "/app/wake_UP/aru-mcp-adapter[test]"
RUN pytest /app/wake_UP/aru-mcp-adapter/tests
RUN mkdir -p /data

VOLUME ["/data"]
EXPOSE 8000
CMD ["aru-wake-mcp"]
