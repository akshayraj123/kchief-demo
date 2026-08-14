#!/bin/sh
# Most hosting platforms (Railway, Render, Fly.io, etc.) inject a $PORT
# env var at runtime and route public traffic to it. Default to 8000
# for local Docker testing where no $PORT is set.
exec uvicorn main:app --app-dir app --host 0.0.0.0 --port "${PORT:-8000}"
