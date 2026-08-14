"""
Modbus TCP SLAVE simulating the vessel's remote IO racks.

This exists purely so the demo runs without real hardware. In production
you point app/modbus_client.py at the real IO rack's IP:port instead of
running this file - the client/register map does not change.

Register map (matches config/io_points.json 'address' fields):
  Input registers   (FC04) -> AI module analog values (scaled integers)
  Discrete inputs    (FC02) -> DI module contacts
  Coils              (FC01/05) -> DO module outputs
  Holding registers   (FC03/06) -> AO module setpoints
"""
import asyncio
import json
import random
from pathlib import Path

from pymodbus.datastore import ModbusSequentialDataBlock, ModbusServerContext
from pymodbus.server import StartAsyncTcpServer

# pymodbus renamed ModbusSlaveContext -> ModbusDeviceContext partway through
# the 3.x series (fully removed the old name by 3.11+). Support both so this
# runs regardless of which 3.x you have installed.
try:
    from pymodbus.datastore import ModbusSlaveContext
except ImportError:
    from pymodbus.datastore import ModbusDeviceContext as ModbusSlaveContext

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "io_points.json"


def load_config():
    with open(CONFIG_PATH, encoding="utf-8-sig") as f:
        return json.load(f)


async def simulate_values(context, cfg, unit_id):
    """Randomly walk analog values and occasionally flip digital contacts."""
    ai_points, di_points = [], []
    for module in cfg["modules"]:
        if module["type"] == "AI":
            ai_points += module["points"]
        elif module["type"] == "DI":
            di_points += module["points"]

    slave = context[unit_id]

    while True:
        # Analog inputs: random walk around sim_center, store as raw int (value / scale)
        for p in ai_points:
            center = p.get("sim_center", 50)
            noise = p.get("sim_noise", 1)
            value = max(0, random.gauss(center, noise))
            raw = int(round(value / p.get("scale", 1)))
            slave.setValues(4, p["address"], [raw & 0xFFFF])  # FC04 input registers

        # Digital inputs: rare random alarm blip for demo purposes (~0.4% chance/tick)
        for p in di_points:
            current = slave.getValues(2, p["address"], count=1)[0]
            if random.random() < 0.004:
                current = 1 - current
            slave.setValues(2, p["address"], [current])

        await asyncio.sleep(1.0)


async def main():
    cfg = load_config()
    unit_id = cfg["modbus"]["unit_id"]
    host = cfg["modbus"]["host"]
    port = cfg["modbus"]["port"]

    store = ModbusSlaveContext(
        di=ModbusSequentialDataBlock(1, [0] * 200),   # discrete inputs (DI)
        co=ModbusSequentialDataBlock(1, [0] * 200),   # coils (DO)
        hr=ModbusSequentialDataBlock(1, [0] * 200),   # holding registers (AO)
        ir=ModbusSequentialDataBlock(1, [0] * 200),   # input registers (AI)
    )
    # Points using alarm_state=0 (alarm fires when NOT active) must start "on":
    store.setValues(2, 4, [1])   # GEN1.RUN
    store.setValues(2, 14, [1])  # GEN2.RUN
    store.setValues(2, 17, [1])  # IGG.BLOWER.RUN

    try:
        context = ModbusServerContext(slaves={unit_id: store}, single=False)
    except TypeError:
        # newer pymodbus renamed this kwarg slaves= -> devices=
        context = ModbusServerContext(devices={unit_id: store}, single=False)

    print(f"[modbus_simulator] Simulated IO racks on {host}:{port} (unit {unit_id})")
    asyncio.create_task(simulate_values(context, cfg, unit_id))
    await StartAsyncTcpServer(context=context, address=(host, port))


if __name__ == "__main__":
    asyncio.run(main())
