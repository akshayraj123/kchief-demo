"""
Modbus TCP MASTER - polls the real (or simulated) IO racks.

To connect to real Kongsberg / third-party remote IO instead of the demo
simulator: just change "host"/"port" in config/io_points.json to the rack's
address and, if needed, adjust unit_id and register addresses to match the
rack's documented Modbus map. Nothing else in this file has to change.
"""
import asyncio
from pymodbus.client import AsyncModbusTcpClient

from alarm_engine import AlarmEngine


class IOState:
    """Holds the latest polled value of every configured IO point.

    Calibration offsets are held here too and applied centrally - this is
    the single point where a raw signal becomes the "engineering value"
    that is broadcast to every connected HMI client and used for alarm
    evaluation, mirroring how signal conditioning works on a real AMS
    processor (K-Chief / Terasaki / Aconis / Lyngsø Marine). A client never
    computes its own copy of the calibrated value.
    """

    def __init__(self, cfg, offsets=None):
        self.cfg = cfg
        self.values = {}  # tag -> {raw, value_uncal, value, unit, desc, module_id, type}
        self.connected = False
        self.offsets = dict(offsets or {})  # tag -> offset (engineering units)

    def get_offset(self, tag):
        return self.offsets.get(tag, 0)

    def set_offset(self, tag, offset):
        self.offsets[tag] = float(offset)

    def snapshot(self):
        return {
            "connected": self.connected,
            "modules": [
                {
                    "module_id": m["module_id"],
                    "name": m["name"],
                    "type": m["type"],
                    "group": m.get("group"),
                    "points": [self.values.get(p["tag"], {}) for p in m["points"]],
                }
                for m in self.cfg["modules"]
            ],
        }


async def poll_loop(cfg, io_state: IOState, alarm_engine: AlarmEngine, on_update):
    mb = cfg["modbus"]
    client = AsyncModbusTcpClient(mb["host"], port=mb["port"])
    unit_id = mb["unit_id"]
    interval = mb.get("poll_interval_s", 1.0)

    while True:
        try:
            if not client.connected:
                await client.connect()

            for module in cfg["modules"]:
                for point in module["points"]:
                    tag = point["tag"]
                    addr = point["address"]

                    if module["type"] == "AI":
                        rr = await client.read_input_registers(addr, count=1, slave=unit_id)
                        if rr.isError():
                            continue
                        raw = rr.registers[0]
                        value_uncal = round(raw * point.get("scale", 1), 3)
                        offset = io_state.get_offset(tag)
                        calibrated = round(value_uncal + offset, 3)
                        io_state.values[tag] = {
                            **point, "module_id": module["module_id"],
                            "type": "AI", "raw": raw,
                            "value_uncal": value_uncal,  # pre-calibration engineering value
                            "offset": offset,
                            "value": calibrated,          # calibrated value - used everywhere
                        }
                        # Alarm limits are evaluated against the CALIBRATED value, same as
                        # every other page/client sees, so a sensor offset entered on the
                        # Settings page also corrects when alarms trip - not just the display.
                        alarm_engine.update(module["module_id"], "AI", point, raw, calibrated)

                    elif module["type"] == "DI":
                        rr = await client.read_discrete_inputs(addr, count=1, slave=unit_id)
                        if rr.isError():
                            continue
                        raw = int(rr.bits[0])
                        io_state.values[tag] = {
                            **point, "module_id": module["module_id"],
                            "type": "DI", "raw": raw, "value": raw,
                        }
                        alarm_engine.update(module["module_id"], "DI", point, raw, None)

                    elif module["type"] == "DO":
                        rr = await client.read_coils(addr, count=1, slave=unit_id)
                        if rr.isError():
                            continue
                        raw = int(rr.bits[0])
                        io_state.values[tag] = {
                            **point, "module_id": module["module_id"],
                            "type": "DO", "raw": raw, "value": raw,
                        }

                    elif module["type"] == "AO":
                        rr = await client.read_holding_registers(addr, count=1, slave=unit_id)
                        if rr.isError():
                            continue
                        raw = rr.registers[0]
                        scaled = round(raw * point.get("scale", 1), 3)
                        io_state.values[tag] = {
                            **point, "module_id": module["module_id"],
                            "type": "AO", "raw": raw, "value": scaled,
                        }

            io_state.connected = True

        except (ConnectionError, OSError) as e:
            io_state.connected = False
            print(f"[modbus_client] cannot reach {mb['host']}:{mb['port']} -> {e}")
            try:
                await client.close()
            except Exception:
                pass
        except Exception as e:
            # Catch-all so a pymodbus API mismatch or anything unexpected shows
            # up in the terminal instead of silently leaving the link "DOWN".
            io_state.connected = False
            import traceback
            print(f"[modbus_client] unexpected error during poll: {e}")
            traceback.print_exc()

        await on_update()
        await asyncio.sleep(interval)


async def write_coil(cfg, tag_address, value):
    mb = cfg["modbus"]
    client = AsyncModbusTcpClient(mb["host"], port=mb["port"])
    await client.connect()
    await client.write_coil(tag_address, value, slave=mb["unit_id"])
    await client.close()


async def write_register(cfg, address, raw_value):
    mb = cfg["modbus"]
    client = AsyncModbusTcpClient(mb["host"], port=mb["port"])
    await client.connect()
    await client.write_register(address, raw_value, slave=mb["unit_id"])
    await client.close()
