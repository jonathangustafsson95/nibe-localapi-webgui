import asyncio
import contextlib
import logging
import secrets
import time

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .config import get_settings
from .nibe_client import NibeClient
from .notifier import Notifier
from .poller import Poller
from .store import Store

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("nibe.main")

settings = get_settings()
security = HTTPBasic()

app = FastAPI(title="NIBE S325 Monitor")
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


def require_auth(credentials: HTTPBasicCredentials = Depends(security)) -> None:
    valid_user = secrets.compare_digest(credentials.username, settings.webui_username)
    valid_pass = secrets.compare_digest(credentials.password, settings.webui_password)
    if not (valid_user and valid_pass):
        raise HTTPException(status_code=401, detail="Invalid credentials", headers={"WWW-Authenticate": "Basic"})


async def _poll_loop(poller: Poller) -> None:
    while True:
        try:
            await poller.poll_once()
        except Exception:
            logger.exception("Unhandled error in poll loop")
        await asyncio.sleep(settings.poll_interval_seconds)


@app.on_event("startup")
async def startup() -> None:
    store = Store(settings.db_path)
    await store.connect()
    client = NibeClient(settings)
    notifier = Notifier(settings)
    poller = Poller(settings, client, store, notifier)

    app.state.store = store
    app.state.client = client
    app.state.poller = poller
    app.state.poll_task = asyncio.create_task(_poll_loop(poller))


@app.on_event("shutdown")
async def shutdown() -> None:
    app.state.poll_task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await app.state.poll_task
    await app.state.client.aclose()
    await app.state.store.close()


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, _: None = Depends(require_auth)):
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        {"device_id": settings.nibe_device_id, "read_only_mode": settings.read_only_mode},
    )


@app.get("/api/status")
async def api_status(_: None = Depends(require_auth)):
    store: Store = app.state.store
    status = await store.latest_device_status()
    return {
        "device_status": status,
        "consecutive_failures": app.state.poller.consecutive_failures,
    }


@app.get("/api/points")
async def api_points(_: None = Depends(require_auth)):
    store: Store = app.state.store
    return await store.latest_points()


@app.get("/api/notifications")
async def api_notifications(_: None = Depends(require_auth)):
    store: Store = app.state.store
    keys = await store.active_notification_keys()
    return {"active": sorted(keys)}


@app.get("/api/history/{variable_id}")
async def api_history(variable_id: int, hours: float = 24.0, _: None = Depends(require_auth)):
    store: Store = app.state.store
    since_ts = time.time() - hours * 3600
    return await store.history(variable_id, since_ts)


def _require_writes_enabled() -> None:
    if settings.read_only_mode:
        raise HTTPException(
            status_code=403,
            detail="Read-only mode: mode changes are disabled (set READ_ONLY_MODE=false to enable)",
        )


@app.post("/api/mode/aid")
async def set_aid_mode(payload: dict, _: None = Depends(require_auth)):
    _require_writes_enabled()
    mode = payload.get("aidMode")
    if mode not in ("off", "on"):
        raise HTTPException(status_code=400, detail="aidMode must be 'off' or 'on'")
    await app.state.client.set_aid_mode(settings.nibe_device_id, mode)
    return {"status": "ok"}


@app.post("/api/mode/smart")
async def set_smart_mode(payload: dict, _: None = Depends(require_auth)):
    _require_writes_enabled()
    mode = payload.get("smartMode")
    if mode not in ("normal", "away"):
        raise HTTPException(status_code=400, detail="smartMode must be 'normal' or 'away'")
    await app.state.client.set_smart_mode(settings.nibe_device_id, mode)
    return {"status": "ok"}
