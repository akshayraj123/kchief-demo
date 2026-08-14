import asyncio
import json
import platform
import time
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
import jwt

import database as db
from alarm_engine import AlarmEngine
from modbus_client import IOState, poll_loop, write_coil

try:
    from sim_server import start_sim_server, stop_sim_server
    SIM_AVAILABLE = True
except Exception as _sim_e:
    SIM_AVAILABLE = False
    SIM_ERR = str(_sim_e)
    start_sim_server = None
    stop_sim_server = None

BASE_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = BASE_DIR / "config" / "io_points.json"
STATIC_DIR = BASE_DIR / "static"

with open(CONFIG_PATH, encoding="utf-8-sig") as f:
    CFG = json.load(f)

CFG.setdefault("simulate", True)

import os
JWT_SECRET = os.environ.get("AMS_JWT_SECRET", "avatec-demo-secret")
JWT_ALGORITHM = "HS256"
JWT_EXP_HOURS = 24

ROLE_VIEWER = 0
ROLE_OPERATOR = 1
ROLE_ENGINEER = 2
ROLE_ECR = 3
ROLE_CARGO_CTRL = 4
ROLE_MASTER = 5
ROLE_ADMIN = 6

ROLE_NAMES = {
    ROLE_VIEWER: "VIEWER",
    ROLE_OPERATOR: "OPERATOR",
    ROLE_ENGINEER: "ENGINEER",
    ROLE_ECR: "ECR",
    ROLE_CARGO_CTRL: "CARGO_CTRL",
    ROLE_MASTER: "MASTER",
    ROLE_ADMIN: "ADMIN",
}

USERS = {
    "viewer": {"password": "view123", "role": ROLE_VIEWER},
    "operator": {"password": "opr123", "role": ROLE_OPERATOR},
    "engineer": {"password": "eng123", "role": ROLE_ENGINEER},
    "ecr": {"password": "ecr123", "role": ROLE_ECR},
    "cargo_ctrl": {"password": "cargo123", "role": ROLE_CARGO_CTRL},
    "master": {"password": "master123", "role": ROLE_MASTER},
    "admin": {"password": "admin123", "role": ROLE_ADMIN},
}

app = FastAPI(title="AVATEC Alarm Monitoring System (Demo)")
START_TS = time.time()

io_state = IOState(CFG)
alarm_engine = AlarmEngine()
_sim_server_task = None
_sim_tick_task = None

connected_clients: set[WebSocket] = set()

security = HTTPBearer(auto_error=False)


class LoginRequest(BaseModel):
    username: str
    password: str


def create_jwt_token(sub: str, role: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": sub,
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=JWT_EXP_HOURS)).timestamp()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_jwt_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    except Exception:
        return None


def get_current_user(credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)) -> dict:
    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_jwt_token(credentials.credentials)
    if not payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return {
        "sub": payload["sub"],
        "role": payload["role"],
        "role_name": ROLE_NAMES.get(payload["role"], "UNKNOWN"),
    }


def require_role(min_role: int):
    def checker(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] < min_role:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {ROLE_NAMES.get(min_role, 'UNKNOWN')}+",
            )
        return user
    return checker


async def broadcast_state():
    if alarm_engine.unsilence_pending:
        alarm_engine.silenced = False
        alarm_engine.unsilence_pending = False
    if not connected_clients:
        return
    payload = json.dumps({
        "type": "state",
        "io": io_state.snapshot(),
        "alarms": alarm_engine.to_list(),
        "has_unacked": alarm_engine.has_unacked(),
        "silenced": alarm_engine.silenced,
        "offsets": io_state.offsets,
    })
    dead = []
    for ws in connected_clients:
        try:
            await ws.send_text(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        connected_clients.discard(ws)


@app.on_event("startup")
async def startup():
    global _sim_server_task, _sim_tick_task
    db.init_db()
    io_state.offsets = db.get_all_offsets()
    try:
        if start_sim_server is not None:
            _sim_server_task, _sim_tick_task = start_sim_server()
            print(f"[startup] Modbus simulator running on {CFG['modbus']['host']}:{CFG['modbus']['port']} unit={CFG['modbus']['unit_id']}")
        else:
            print(f"[startup] WARNING: simulator unavailable ({SIM_ERR})")
    except Exception as e:
        print(f"[startup] Simulator failed to start: {e}")
    asyncio.create_task(poll_loop(CFG, io_state, alarm_engine, broadcast_state))


@app.on_event("shutdown")
async def shutdown():
    global _sim_server_task, _sim_tick_task
    if stop_sim_server is not None and (_sim_server_task or _sim_tick_task):
        stop_sim_server(_sim_server_task, _sim_tick_task)
        print("[shutdown] Modbus simulator stopped")


@app.post("/api/login")
async def login(req: LoginRequest):
    user = USERS.get(req.username)
    if not user or user["password"] != req.password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password",
        )
    token = create_jwt_token(req.username, user["role"])
    return {
        "ok": True,
        "token": token,
        "user": {
            "sub": req.username,
            "role": user["role"],
            "role_name": ROLE_NAMES[user["role"]],
        },
    }


@app.get("/api/me")
async def me(user: dict = Depends(get_current_user)):
    return {
        "ok": True,
        "user": user,
    }


@app.get("/api/state")
async def get_state():
    return {
        "io": io_state.snapshot(),
        "alarms": alarm_engine.to_list(),
        "has_unacked": alarm_engine.has_unacked(),
        "silenced": alarm_engine.silenced,
        "offsets": io_state.offsets,
    }


@app.get("/api/history")
async def get_history(limit: int = 200):
    return db.get_history(limit)


class AckRequest(BaseModel):
    tag: str
    ack_by: str = "OPERATOR"


@app.post("/api/alarms/ack")
async def ack_alarm(req: AckRequest):
    alarm_engine.ack(req.tag, req.ack_by)
    await broadcast_state()
    return {"ok": True}


@app.post("/api/alarms/ack_all")
async def ack_all(ack_by: str = "OPERATOR", user: dict = Depends(require_role(ROLE_OPERATOR))):
    alarm_engine.ack_all(ack_by)
    await broadcast_state()
    return {"ok": True}


@app.post("/api/alarms/silence")
async def silence(user: dict = Depends(require_role(ROLE_OPERATOR))):
    alarm_engine.silenced = True
    await broadcast_state()
    return {"ok": True}


@app.post("/api/alarms/unsilence")
async def unsilence(user: dict = Depends(require_role(ROLE_OPERATOR))):
    alarm_engine.silenced = False
    await broadcast_state()
    return {"ok": True}


@app.get("/api/diagnostics")
async def diagnostics():
    modules = []
    for m in CFG["modules"]:
        modules.append({
            "module_id": m["module_id"],
            "name": m["name"],
            "type": m["type"],
            "group": m.get("group"),
            "point_count": len(m["points"]),
        })
    return {
        "link": {
            "connected": io_state.connected,
            "host": CFG["modbus"]["host"],
            "port": CFG["modbus"]["port"],
            "unit_id": CFG["modbus"]["unit_id"],
            "poll_interval_s": CFG["modbus"].get("poll_interval_s", 1.0),
        },
        "simulator": {
            "enabled": CFG.get("simulate", True),
            "available": SIM_AVAILABLE,
            "running": bool(_sim_server_task and not _sim_server_task.done()),
            "error": (None if SIM_AVAILABLE else SIM_ERR),
        },
        "server": {
            "python": platform.python_version(),
            "platform": platform.system(),
            "uptime_s": round(time.time() - START_TS),
        },
        "modules": modules,
        "silenced": alarm_engine.silenced,
    }


class ChannelTestRequest(BaseModel):
    tag: str


@app.post("/api/diagnostics/test_channel")
async def test_channel(req: ChannelTestRequest):
    point = io_state.values.get(req.tag)
    if not point:
        return {"ok": False, "tag": req.tag, "error": "tag not found or not yet polled"}
    return {
        "ok": True,
        "tag": req.tag,
        "last_value": point.get("value"),
        "tested_ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }


class CalibrationRequest(BaseModel):
    tag: str
    offset: float


@app.get("/api/calibration")
async def get_calibration(user: dict = Depends(require_role(ROLE_ENGINEER))):
    return {"offsets": io_state.offsets}


@app.post("/api/calibration")
async def set_calibration(req: CalibrationRequest, user: dict = Depends(require_role(ROLE_ENGINEER))):
    io_state.set_offset(req.tag, req.offset)
    db.set_offset(req.tag, req.offset, updated_by=user["sub"])
    await broadcast_state()
    return {"ok": True, "tag": req.tag, "offset": req.offset}


class DOWriteRequest(BaseModel):
    tag: str
    value: bool


@app.post("/api/do/write")
async def do_write(req: DOWriteRequest, user: dict = Depends(require_role(ROLE_ECR))):
    for module in CFG["modules"]:
        if module["type"] != "DO":
            continue
        for point in module["points"]:
            if point["tag"] == req.tag:
                await write_coil(CFG, point["address"], req.value)
                return {"ok": True}
    return {"ok": False, "error": "tag not found"}


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    connected_clients.add(websocket)
    try:
        await websocket.send_text(json.dumps({
            "type": "state",
            "io": io_state.snapshot(),
            "alarms": alarm_engine.to_list(),
            "has_unacked": alarm_engine.has_unacked(),
            "silenced": alarm_engine.silenced,
            "offsets": io_state.offsets,
        }))
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        connected_clients.discard(websocket)


app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
