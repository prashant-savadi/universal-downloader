"""
headless.py – Headless CLI mode for universal-downloader.

Reads URLs from a JSON file and downloads them **all in parallel** using a
ThreadPoolExecutor.  A Rich Live table updates in real-time as every worker
thread reports progress, giving a clean multi-row progress view in the terminal.
"""
import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, List, Optional

from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from app.core.engine import _DEFAULT_WORKERS, download_video_sync
from app.utils.logger import logger


# Colour mapping for each download status
_STATUS_COLORS: Dict[str, str] = {
    "pending":    "dim white",
    "starting":   "cyan",
    "downloading": "yellow",
    "recording":  "yellow",
    "processing": "bright_blue",
    "fallback_started": "orange3",
    "completed":  "bright_green",
    "failed":     "bright_red",
}


def run_headless(
    json_path: str,
    output_dir: str,
    max_workers: Optional[int] = None,
) -> None:
    """Entry-point for the ``--no-gui`` mode.

    Reads a JSON file containing a ``urls`` key, then downloads all URLs
    **in parallel** while rendering a live Rich terminal table.

    Args:
        json_path: Path to the JSON file containing ``{"urls": [...]}``.
        output_dir: Directory where downloaded files will be saved.
        max_workers: Maximum parallel download threads.  Defaults to
            ``min(32, cpu_count * 2)``.
    """
    logger.info(f"Headless: Starting with JSON input '{json_path}'.")

    # ------------------------------------------------------------------ load
    if not os.path.exists(json_path):
        logger.error(f"Headless: JSON file not found: {json_path}")
        raise FileNotFoundError(f"JSON input file does not exist: {json_path}")

    try:
        with open(json_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            urls: List[str] = data.get("urls", [])
    except Exception as exc:
        logger.error(f"Headless: Failed to parse JSON – {exc}")
        raise ValueError(f"Failed to parse JSON: {exc}") from exc

    if not urls:
        logger.warning("Headless: No URLs found in the JSON file.")
        Console().print("[yellow]No URLs to download.[/yellow]")
        return

    os.makedirs(output_dir, exist_ok=True)
    workers = max_workers or min(_DEFAULT_WORKERS, len(urls))
    logger.info(
        f"Headless: Downloading {len(urls)} URL(s) with {workers} parallel worker(s)."
    )

    # -------------------------------------------------- shared mutable state
    # Each worker thread writes only to its own key; the lock only scopes
    # the Live.update() call to keep Rich's internal buffer consistent.
    states: Dict[str, dict] = {
        u: {"status": "pending", "percentage": 0.0, "speed": "-", "eta": "-"}
        for u in urls
    }
    lock = threading.Lock()

    # -------------------------------------------------------- table renderer
    def generate_table() -> Panel:
        """Build a Rich Table reflecting the latest per-URL state."""
        table = Table(
            show_header=True,
            header_style="bold magenta",
            border_style="bright_black",
            expand=True,
        )
        table.add_column("#",       justify="right",  width=4,  no_wrap=True)
        table.add_column("URL",     justify="left",   ratio=5,  no_wrap=True)
        table.add_column("Status",  justify="center", width=16, no_wrap=True)
        table.add_column("Progress",justify="right",  width=9,  no_wrap=True)
        table.add_column("Speed",   justify="right",  width=12, no_wrap=True)
        table.add_column("ETA",     justify="right",  width=8,  no_wrap=True)

        for idx, (u, s) in enumerate(states.items(), start=1):
            short_url = (u[:55] + "…") if len(u) > 56 else u
            color     = _STATUS_COLORS.get(s["status"], "white")
            bar_done  = int(s["percentage"] / 5)          # 20-char wide bar
            bar_str   = "█" * bar_done + "░" * (20 - bar_done)
            pct_str   = f"{s['percentage']:>5.1f}%"

            table.add_row(
                str(idx),
                short_url,
                Text(s["status"], style=color),
                pct_str,
                s["speed"],
                s["eta"],
            )

        completed = sum(1 for s in states.values() if s["status"] == "completed")
        failed    = sum(1 for s in states.values() if s["status"] == "failed")
        title = (
            f"[bold cyan]Universal Downloader[/] – [white]{len(urls)}[/] task(s) | "
            f"[green]{completed}[/] done · [red]{failed}[/] failed · "
            f"[cyan]{workers}[/] workers"
        )
        return Panel(table, title=title, border_style="magenta")

    # ---------------------------------------------- per-thread state update
    def make_callback(live: Live) -> callable:
        """Factory: produces a thread-safe progress callback bound to *live*."""
        def callback(data: dict) -> None:
            url = data.get("url", "")
            if url not in states:
                return
            states[url].update({
                "status":     data.get("status",     states[url]["status"]),
                "percentage": data.get("percentage", states[url]["percentage"]),
                "speed":      data.get("speed",      states[url]["speed"]),
                "eta":        data.get("eta",        states[url]["eta"]),
            })
            with lock:
                live.update(generate_table())
        return callback

    # -------------------------------------------- parallel execution + live
    console = Console()
    with Live(generate_table(), console=console, refresh_per_second=8) as live:

        # Mark all URLs as "starting" before submitting
        for u in urls:
            states[u]["status"] = "starting"
        live.update(generate_table())

        with ThreadPoolExecutor(max_workers=workers) as pool:
            future_to_url = {
                pool.submit(
                    download_video_sync, u, output_dir, make_callback(live)
                ): u
                for u in urls
            }
            for future in as_completed(future_to_url):
                url = future_to_url[future]
                try:
                    ok = future.result()
                    if ok and states[url]["status"] != "completed":
                        states[url]["status"] = "completed"
                        states[url]["percentage"] = 100.0
                except Exception as exc:
                    logger.error(f"Headless: Exception for {url}: {exc}")
                    states[url]["status"] = "failed"
                with lock:
                    live.update(generate_table())

    # -------------------------------------------------------- final summary
    completed = sum(1 for s in states.values() if s["status"] == "completed")
    failed    = len(urls) - completed
    logger.info(f"Headless: All done. {completed} succeeded, {failed} failed.")
    console.print(
        f"\n[bold green]✔ {completed}/{len(urls)} download(s) completed.[/bold green]"
        + (f"  [bold red]✘ {failed} failed.[/bold red]" if failed else "")
    )
