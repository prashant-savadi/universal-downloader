"""
server.py – FastAPI application for the Universal Downloader Web UI.

Key design decisions for parallel downloads
-------------------------------------------
* A single ``ThreadPoolExecutor`` is created at startup and shared across
  all download requests.  Its size is ``min(32, cpu_count * 2)`` so the
  system is used fully without spawning runaway threads.
* ``asyncio.gather()`` launches all URL coroutines simultaneously, making
  the API non-blocking even for large batches.
* Progress updates are bridged from worker threads back to the main asyncio
  event loop with ``run_coroutine_threadsafe``, keeping WebSocket broadcasts
  thread-safe.
"""
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from typing import List, Optional

from fastapi import BackgroundTasks, FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from app.api.websockets import manager
from app.core.engine import _DEFAULT_WORKERS, download_batch_async
from app.utils.logger import logger

app = FastAPI(title="Universal Downloader API", version="2.0.0")

# Shared state – populated on startup
_loop: Optional[asyncio.AbstractEventLoop] = None
_executor: Optional[ThreadPoolExecutor] = None


# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

@app.on_event("startup")
async def startup_event() -> None:
    """Capture the running event loop and pre-create the shared executor."""
    global _loop, _executor
    _loop     = asyncio.get_running_loop()
    _executor = ThreadPoolExecutor(max_workers=_DEFAULT_WORKERS)
    logger.info(
        f"Server startup: executor ready with {_DEFAULT_WORKERS} max workers."
    )


@app.on_event("shutdown")
async def shutdown_event() -> None:
    """Gracefully drain the thread pool on server shutdown."""
    if _executor:
        _executor.shutdown(wait=True)
    logger.info("Server shutdown: executor drained.")


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class DownloadRequest(BaseModel):
    """Request body accepted by ``POST /api/download``."""
    urls: List[str]
    output_dir: Optional[str] = ""
    max_workers: Optional[int] = None   # caller can override the worker cap


# ---------------------------------------------------------------------------
# Thread-safe WebSocket progress bridge
# ---------------------------------------------------------------------------

def _ws_progress_callback(data: dict) -> None:
    """Bridge worker-thread progress events → main event-loop WS broadcast.

    yt-dlp and the engine run inside thread-pool workers.  WebSocket sends
    must happen on the asyncio event loop, so we use ``run_coroutine_threadsafe``
    to schedule the coroutine from any thread safely.
    """
    if _loop and _loop.is_running():
        asyncio.run_coroutine_threadsafe(manager.broadcast(data), _loop)
    else:
        logger.warning(f"Event loop not running – skipping WS broadcast: {data}")


# ---------------------------------------------------------------------------
# Background task
# ---------------------------------------------------------------------------

async def _handle_downloads(
    urls: List[str],
    output_dir: str,
    max_workers: Optional[int],
) -> None:
    """Background coroutine that runs all URLs in parallel via asyncio.gather."""
    logger.info(
        f"Background task: launching {len(urls)} parallel download(s) → {output_dir}"
    )
    os.makedirs(output_dir, exist_ok=True)

    results = await download_batch_async(
        urls=urls,
        output_dir=output_dir,
        progress_callback=_ws_progress_callback,
        max_workers=max_workers,
    )

    total     = len(results)
    succeeded = sum(results.values())
    logger.info(
        f"Background task: finished. {succeeded}/{total} succeeded."
    )
    # Broadcast a final summary event so the UI can react
    await manager.broadcast({
        "event":     "batch_complete",
        "total":     total,
        "succeeded": succeeded,
        "failed":    total - succeeded,
    })


# ---------------------------------------------------------------------------
# API Endpoints
# ---------------------------------------------------------------------------

@app.post("/api/download", summary="Start parallel video downloads")
async def start_download(
    request: DownloadRequest,
    background_tasks: BackgroundTasks,
) -> dict:
    """Accept a list of URLs and start parallel downloads in the background.

    Returns immediately so the caller can listen to progress via ``/ws``.
    """
    out_dir = (
        request.output_dir
        or os.environ.get("UD_OUTPUT_DIR", os.path.join(os.getcwd(), "downloads"))
    )
    logger.info(
        f"API /download: received {len(request.urls)} URL(s), max_workers={request.max_workers}"
    )
    background_tasks.add_task(
        _handle_downloads, request.urls, out_dir, request.max_workers
    )
    return {
        "message":     f"{len(request.urls)} download(s) started in parallel.",
        "output_dir":  out_dir,
        "max_workers": request.max_workers or _DEFAULT_WORKERS,
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket endpoint – clients connect here to receive live progress JSON."""
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()   # keep-alive; client may send pings
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception as exc:
        logger.error(f"WebSocket error: {exc}")
        manager.disconnect(websocket)


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def read_index() -> str:
    """Serve the single-page Web UI."""
    index_path = os.path.join(os.path.dirname(__file__), "../web/index.html")
    with open(index_path, "r", encoding="utf-8") as fh:
        return fh.read()


# ---------------------------------------------------------------------------
# Server launcher
# ---------------------------------------------------------------------------

def run_server(port: int = 8000) -> None:
    """Boot uvicorn programmatically (called from main.py)."""
    import uvicorn

    logger.info(f"Launching uvicorn on 0.0.0.0:{port}")
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")
