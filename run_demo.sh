#!/usr/bin/env bash
# Starts the simulated IO racks (Modbus TCP slave) and the AMS web server together.
set -e
cd "$(dirname "$0")"

echo "Starting simulated Modbus TCP IO racks on :5020 ..."
python3 app/modbus_simulator.py &
SIM_PID=$!

cleanup() { kill $SIM_PID 2>/dev/null || true; }
trap cleanup EXIT

sleep 1
echo "Starting AMS web server on http://0.0.0.0:8000 ..."
cd app
uvicorn main:app --host 0.0.0.0 --port 8000
