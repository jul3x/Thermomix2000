import logging
import os
import subprocess  # nosec: B404

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from thermomix.config import DEVICES
from thermomix.measure import MeasureException, get_measures
from thermomix.storage import RETENTION_DAYS, get_history, get_latest

app = FastAPI()
logger = logging.getLogger(__name__)

STATIC_DIR = "thermomix/static"

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory="thermomix/templates")


def static_url(path):
    """Static file URL with mtime version, so browsers fetch the new file
    right after deploy instead of using a stale cached copy."""
    try:
        version = int(os.path.getmtime(os.path.join(STATIC_DIR,
                                                    path.lstrip("/"))))
    except OSError:
        version = 0
    return f"{app.url_path_for('static', path=path)}?v={version}"


templates.env.globals["static_url"] = static_url


@app.middleware("http")
async def no_cache(request: Request, call_next):
    response = await call_next(request)
    # HTML and API responses must always be fresh; static files are
    # versioned by static_url() so they can be cached safely.
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response

WATCHDOG_SERVICE = "ac_watchdog.service"
WATCHDOG_LOG_LINES = 1000


def get_service_logs(service, lines):
    try:
        result = subprocess.run(  # nosec: B603, B607
            ["journalctl", "-u", service, "-n", str(lines),
             "--no-pager", "-o", "short-iso"],
            capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        logger.error("Failed to read logs of %s: %s", service, e)
        return f"Error: {e}"
    return result.stdout or result.stderr


# Plain `def` endpoints run in a threadpool - they block on the MODBUS bus
# lock / SQLite and must not stall the event loop.
@app.get("/status")
def status():
    try:
        return get_measures(DEVICES)
    except MeasureException as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/latest")
def latest():
    addresses = [data["address"] for data in DEVICES.values()]
    return get_latest(addresses)


@app.get("/history/{address}")
def history(address: int,
            hours: float = Query(24, gt=0, le=RETENTION_DAYS * 24)):
    if address not in {data["address"] for data in DEVICES.values()}:
        raise HTTPException(status_code=404, detail="Unknown device")
    return get_history(address, hours)


@app.get("/")
def index(request: Request):
    return templates.TemplateResponse("index.html", {
        "request": request,
        "devices": DEVICES,
        "watchdog_service": WATCHDOG_SERVICE,
        "watchdog_logs": get_service_logs(WATCHDOG_SERVICE,
                                          WATCHDOG_LOG_LINES),
    })


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0",
                port=8000)  # nosec: B104 - only for development purposes
