import asyncio
import json
import os
import random
from random import gauss

try:
    from pymodbus.datastore import (
        ModbusSequentialDataBlock,
        ModbusSlaveContext,
        ModbusServerContext,
    )
    from pymodbus.server import StartAsyncTcpServer, ServerAsyncStop
    from pymodbus.device import ModbusDeviceIdentification

    try:
        from pymodbus.server import AsyncModbusTcpServer
    except ImportError:
        AsyncModbusTcpServer = None
except ImportError as e:
    print(f"ERROR: pymodbus is required but could not be imported: {e}")
    print("Install it with: pip install pymodbus==3.6.9")
    raise


_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", "config", "io_points.json")

_stuck_spikes: dict = {}
_di_stuck: dict = {}
_ai_ao_points: list = []
_di_points: list = []
_do_points: list = []
_ao_points: list = []
_slave_ctx = None
_server_ref = None

_cycle_tick_count = 0
_current_alarm_tag = None
_alarm_dwell = 0
_current_di_alarm_tag = None
_di_alarm_dwell = 0


def _load_config():
    with open(_CONFIG_PATH, "r", encoding="utf-8-sig") as f:
        return json.load(f)


def _compute_max_addresses(cfg):
    max_ai_ao = 0
    max_di_do = 0
    for module in cfg["modules"]:
        mtype = module["type"]
        for p in module["points"]:
            addr = p["address"]
            if mtype in ("AI", "AO"):
                if addr > max_ai_ao:
                    max_ai_ao = addr
            elif mtype in ("DI", "DO"):
                if addr > max_di_do:
                    max_di_do = addr
    return max_ai_ao, max_di_do


def _collect_points(cfg):
    global _ai_ao_points, _di_points, _do_points, _ao_points
    _ai_ao_points = []
    _di_points = []
    _do_points = []
    _ao_points = []
    for module in cfg["modules"]:
        mtype = module["type"]
        for p in module["points"]:
            if mtype == "AI":
                _ai_ao_points.append({**p, "_mtype": "AI"})
            elif mtype == "AO":
                _ai_ao_points.append({**p, "_mtype": "AO"})
                _ao_points.append({**p, "_mtype": "AO"})
            elif mtype == "DI":
                _di_points.append({**p, "_mtype": "DI"})
            elif mtype == "DO":
                _do_points.append({**p, "_mtype": "DO"})


def _build_datablocks(cfg):
    global _slave_ctx
    max_ai_ao, max_di_do = _compute_max_addresses(cfg)
    size_ai = max_ai_ao + 200
    size_di = max_di_do + 200

    hr_ai_block = ModbusSequentialDataBlock(0, [0] * size_ai)
    hr_di_block = ModbusSequentialDataBlock(0, [0] * size_di)
    ir_block = ModbusSequentialDataBlock(0, [0] * size_ai)
    di_block = ModbusSequentialDataBlock(0, [0] * size_di)
    co_block = ModbusSequentialDataBlock(0, [0] * size_di)

    for p in _ai_ao_points:
        if "sim_center" in p and "scale" in p:
            raw = int(round(p["sim_center"] / p["scale"]))
            raw = max(0, min(65535, raw))
            addr = p["address"]
            hr_ai_block.setValues(addr, [raw])
            ir_block.setValues(addr, [raw])

    for p in _di_points:
        alarm_state = p.get("alarm_state", 1)
        normal_state = 1 - alarm_state
        addr = p["address"]
        di_block.setValues(addr, [normal_state])
        hr_di_block.setValues(addr, [normal_state])

    for p in _do_points:
        addr = p["address"]
        co_block.setValues(addr, [0])
        hr_di_block.setValues(addr, [0])

    store = ModbusSlaveContext(
        di=di_block,
        co=co_block,
        hr=hr_ai_block,
        ir=ir_block,
        zero_mode=True,
    )
    _slave_ctx = store
    return store, size_ai, size_di


def _build_identity():
    identity = ModbusDeviceIdentification()
    identity.VendorName = "AVATEC Simulation"
    identity.ProductCode = "AMS-SIM"
    identity.ModelName = "K-Chief-Sim"
    identity.MajorMinorRevision = "1.0.0"
    return identity


async def sim_tick():
    global _slave_ctx, _server_ref
    global _cycle_tick_count, _current_alarm_tag, _alarm_dwell
    global _current_di_alarm_tag, _di_alarm_dwell
    slave = _slave_ctx
    while True:
        try:
            _cycle_tick_count += 1

            if _cycle_tick_count % 18 == 0:
                ai_with_limits = []
                for p in _ai_ao_points:
                    alarm = p.get("alarm")
                    if alarm and (
                        alarm.get("HH") is not None or
                        alarm.get("H") is not None or
                        alarm.get("L") is not None or
                        alarm.get("LL") is not None
                    ):
                        ai_with_limits.append(p)
                if ai_with_limits:
                    chosen = random.choice(ai_with_limits)
                    _current_alarm_tag = chosen["tag"]
                    _alarm_dwell = 10

            if _cycle_tick_count % 24 == 0:
                alarm_di_points = []
                for p in _di_points:
                    priority = p.get("priority", "STATUS")
                    if priority in ("CRITICAL", "WARNING"):
                        alarm_di_points.append(p)
                if alarm_di_points:
                    chosen_di = random.choice(alarm_di_points)
                    _current_di_alarm_tag = chosen_di["tag"]
                    _di_alarm_dwell = 8

            for p in _ai_ao_points:
                tag = p["tag"]
                addr = p["address"]
                scale = p.get("scale", 1)
                center = p.get("sim_center")
                noise = p.get("sim_noise")

                if center is None or noise is None:
                    continue

                if tag in _stuck_spikes:
                    remaining = _stuck_spikes[tag]
                    effective_noise = noise * 6
                    remaining -= 1
                    if remaining <= 0:
                        del _stuck_spikes[tag]
                    else:
                        _stuck_spikes[tag] = remaining
                else:
                    effective_noise = noise
                    if random.random() < 0.01:
                        _stuck_spikes[tag] = 8
                        effective_noise = noise * 6

                new_scaled = center + gauss(0, effective_noise)
                raw = int(round(new_scaled / scale))
                raw = max(0, min(65535, raw))

                if tag == _current_alarm_tag and _alarm_dwell > 0:
                    alarm = p.get("alarm", {})
                    hh = alarm.get("HH")
                    h = alarm.get("H")
                    ll = alarm.get("LL")
                    l = alarm.get("L")
                    if hh is not None:
                        forced_scaled = hh * 1.05
                    elif h is not None:
                        forced_scaled = h * 1.05
                    elif ll is not None:
                        forced_scaled = ll * 0.95
                    elif l is not None:
                        forced_scaled = l * 0.95
                    else:
                        forced_scaled = new_scaled
                    raw = int(round(forced_scaled / scale))
                    raw = max(0, min(65535, raw))

                slave.setValues(3, addr, [raw])
                slave.setValues(4, addr, [raw])

            if _alarm_dwell > 0:
                _alarm_dwell -= 1
                if _alarm_dwell == 0:
                    _current_alarm_tag = None

            for p in _di_points:
                tag = p["tag"]
                addr = p["address"]
                alarm_state = p.get("alarm_state", 1)
                normal_state = 1 - alarm_state

                if tag in _di_stuck:
                    remaining = _di_stuck[tag]
                    value = alarm_state
                    remaining -= 1
                    if remaining <= 0:
                        del _di_stuck[tag]
                        value = normal_state
                    else:
                        _di_stuck[tag] = remaining
                else:
                    value = normal_state
                    if random.random() < 0.03:
                        duration = random.randint(4, 12)
                        _di_stuck[tag] = duration
                        value = alarm_state

                if tag == _current_di_alarm_tag and _di_alarm_dwell > 0:
                    value = alarm_state

                slave.setValues(2, addr, [value])

            if _di_alarm_dwell > 0:
                _di_alarm_dwell -= 1
                if _di_alarm_dwell == 0:
                    _current_di_alarm_tag = None

        except Exception as e:
            print(f"[sim_tick] error: {e}")

        await asyncio.sleep(0.8)


def start_sim_server():
    global _server_ref, _slave_ctx
    cfg = _load_config()
    _collect_points(cfg)
    store, size_ai, size_di = _build_datablocks(cfg)

    mb = cfg["modbus"]
    host = mb["host"]
    port = mb["port"]
    unit_id = mb["unit_id"]

    try:
        context = ModbusServerContext(slaves={unit_id: store}, single=False)
    except TypeError:
        context = ModbusServerContext(devices={unit_id: store}, single=False)

    identity = _build_identity()

    server = asyncio.create_task(
        StartAsyncTcpServer(
            context=context,
            identity=identity,
            address=(host, port),
        )
    )
    _server_ref = server
    sim_task = asyncio.create_task(sim_tick())
    return server, sim_task


def stop_sim_server(server, task):
    try:
        task.cancel()
    except Exception:
        pass
    try:
        server.cancel()
    except Exception:
        pass


if __name__ == "__main__":
    import asyncio

    async def main():
        cfg = _load_config()
        mb = cfg["modbus"]
        print(f"[sim_server] starting on {mb['host']}:{mb['port']} unit={mb['unit_id']}")
        server, task = start_sim_server()
        try:
            await server
        except asyncio.CancelledError:
            pass
        finally:
            stop_sim_server(server, task)

    asyncio.run(main())
