"""
engine.py – Orchestrator that drives primary (yt-dlp) and fallback (Playwright)
download methods.  Supports both single-URL and *parallel* batch downloads,
automatically scaling to available CPU cores.
"""
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Callable, Dict, List, Optional

from app.core.fallback_recorder import download_with_fallback
from app.core.yt_dlp_handler import download_with_ytdlp
from app.utils.logger import logger

# Default worker count: match logical CPU count (I/O-heavy work benefits from
# going above core count, but cap at a sensible upper-bound).
_DEFAULT_WORKERS: int = min(32, (os.cpu_count() or 4) * 2)


# ---------------------------------------------------------------------------
# Single-URL helpers
# ---------------------------------------------------------------------------

def download_video_sync(
    url: str,
    output_dir: str,
    progress_callback: Optional[Callable[[dict], None]] = None,
) -> bool:
    """Synchronous, single-URL orchestrator (used by CLI worker threads).

    Tries yt-dlp first; falls back to Playwright screen-recorder on failure.

    Args:
        url: The video page URL to download.
        output_dir: Destination directory for the downloaded file.
        progress_callback: Optional callable receiving progress dicts.

    Returns:
        True on success, False if all methods failed.
    """
    logger.info(f"Engine: Attempting primary method (yt-dlp) for {url}")
    success = download_with_ytdlp(url, output_dir, progress_callback)

    if not success:
        logger.warning(
            f"Engine: yt-dlp failed for {url}. Attempting fallback (Playwright)."
        )
        # Playwright is async; create a dedicated event loop per thread so that
        # multiple worker threads can each run their own async fallback without
        # sharing or blocking a single global loop.
        loop = asyncio.new_event_loop()
        try:
            success = loop.run_until_complete(
                download_with_fallback(url, output_dir, progress_callback)
            )
        finally:
            loop.close()

    if success:
        logger.info(f"Engine: Successfully downloaded {url}")
    else:
        logger.error(f"Engine: All methods failed for {url}")
        if progress_callback:
            progress_callback(
                {"url": url, "status": "failed", "percentage": 0.0, "speed": "N/A", "eta": "N/A"}
            )

    return success


async def download_video_async(
    url: str,
    output_dir: str,
    progress_callback: Optional[Callable[[dict], None]] = None,
    executor: Optional[ThreadPoolExecutor] = None,
) -> bool:
    """Async single-URL orchestrator for the FastAPI backend.

    Runs the synchronous yt-dlp handler inside a thread-pool executor so it
    does not block the event loop, then falls back to the async Playwright
    recorder if needed.

    Args:
        url: The video page URL to download.
        output_dir: Destination directory for the downloaded file.
        progress_callback: Optional callable receiving progress dicts.
        executor: Thread-pool executor shared across concurrent tasks.

    Returns:
        True on success, False if all methods failed.
    """
    logger.info(f"Engine: Attempting primary method (yt-dlp) for {url}")
    loop = asyncio.get_running_loop()

    # yt-dlp is fully synchronous – offload to executor to keep the event loop free.
    success = await loop.run_in_executor(
        executor, download_with_ytdlp, url, output_dir, progress_callback
    )

    if not success:
        logger.warning(
            f"Engine: yt-dlp failed for {url}. Attempting fallback (Playwright)."
        )
        success = await download_with_fallback(url, output_dir, progress_callback)

    if success:
        logger.info(f"Engine: Successfully downloaded {url}")
    else:
        logger.error(f"Engine: All methods failed for {url}")
        if progress_callback:
            progress_callback(
                {"url": url, "status": "failed", "percentage": 0.0, "speed": "N/A", "eta": "N/A"}
            )

    return success


# ---------------------------------------------------------------------------
# Batch helpers – the core of the parallelism feature
# ---------------------------------------------------------------------------

def download_batch_sync(
    urls: List[str],
    output_dir: str,
    progress_callback: Optional[Callable[[dict], None]] = None,
    max_workers: Optional[int] = None,
) -> Dict[str, bool]:
    """Download multiple URLs **in parallel** using a ThreadPoolExecutor.

    Each URL runs in its own thread, calling :func:`download_video_sync`.
    Worker count defaults to ``min(32, cpu_count * 2)`` so the system is
    utilised efficiently for I/O-bound network downloads.

    Args:
        urls: List of video page URLs to download.
        output_dir: Shared destination directory for all downloads.
        progress_callback: Thread-safe callable receiving per-URL progress dicts.
        max_workers: Explicit worker cap. ``None`` uses the library default.

    Returns:
        Mapping of ``{url: success_bool}`` for every submitted URL.
    """
    workers = max_workers or _DEFAULT_WORKERS
    os.makedirs(output_dir, exist_ok=True)
    logger.info(
        f"Batch-sync: Starting {len(urls)} downloads with {workers} workers."
    )

    results: Dict[str, bool] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        future_to_url = {
            pool.submit(download_video_sync, url, output_dir, progress_callback): url
            for url in urls
        }
        for future in as_completed(future_to_url):
            url = future_to_url[future]
            try:
                results[url] = future.result()
            except Exception as exc:
                logger.error(f"Batch-sync: Unhandled exception for {url}: {exc}")
                results[url] = False

    completed = sum(v for v in results.values())
    logger.info(
        f"Batch-sync: Finished. {completed}/{len(urls)} succeeded."
    )
    return results


async def download_batch_async(
    urls: List[str],
    output_dir: str,
    progress_callback: Optional[Callable[[dict], None]] = None,
    max_workers: Optional[int] = None,
) -> Dict[str, bool]:
    """Download multiple URLs **in parallel** using asyncio + a shared ThreadPoolExecutor.

    All coroutines are launched simultaneously via :func:`asyncio.gather`, and
    the shared executor prevents spawning an unbounded number of OS threads.

    Args:
        urls: List of video page URLs to download.
        output_dir: Shared destination directory for all downloads.
        progress_callback: Callable receiving per-URL progress dicts
            (must be thread-safe; wrapping with ``run_coroutine_threadsafe``
            is handled in the API layer).
        max_workers: Explicit worker cap. ``None`` uses the library default.

    Returns:
        Mapping of ``{url: success_bool}`` for every submitted URL.
    """
    workers = max_workers or _DEFAULT_WORKERS
    os.makedirs(output_dir, exist_ok=True)
    logger.info(
        f"Batch-async: Starting {len(urls)} downloads with up to {workers} workers."
    )

    with ThreadPoolExecutor(max_workers=workers) as executor:
        tasks = [
            download_video_async(url, output_dir, progress_callback, executor)
            for url in urls
        ]
        outcomes = await asyncio.gather(*tasks, return_exceptions=True)

    results: Dict[str, bool] = {}
    for url, outcome in zip(urls, outcomes):
        if isinstance(outcome, Exception):
            logger.error(f"Batch-async: Unhandled exception for {url}: {outcome}")
            results[url] = False
        else:
            results[url] = bool(outcome)

    completed = sum(v for v in results.values())
    logger.info(
        f"Batch-async: Finished. {completed}/{len(urls)} succeeded."
    )
    return results
