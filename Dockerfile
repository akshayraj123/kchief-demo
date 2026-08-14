FROM python:3.12-slim

WORKDIR /srv

# System deps needed to build pymodbus/uvicorn extras
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-server.txt .
RUN pip install --no-cache-dir -r requirements-server.txt

# Only copy what the server actually needs at runtime
COPY app/ app/
COPY static/ static/
COPY config/ config/
COPY start.sh .
RUN chmod +x start.sh

# data/ (SQLite alarms DB) is created automatically on first run
EXPOSE 8000

CMD ["./start.sh"]
