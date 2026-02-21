"""
yt_dlp_handler.py – Primary download engine using yt-dlp.
Emits progress events including file size (downloaded and total)
so callers can display human-readable size information.
"""
import os
import re
from typing import Callable, Optional

import yt_dlp

from app.utils.logger import logger


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _strip_ansi(text: str) -> str:
    """Remove ANSI escape codes (colours, cursor moves, etc.) from *text*."""
    ansi = re.compile(r'\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])')
    return ansi.sub('', text)


def _clean_pct(percent_str: str) -> float:
    """Parse a percentage string such as '  57.3%' → 57.3."""
    try:
        return float(_strip_ansi(percent_str).replace('%', '').strip())
    except (ValueError, AttributeError):
        return 0.0


def _fmt_bytes(num_bytes: Optional[int]) -> str:
    """Format a byte count into a human-readable string (e.g. '128.4 MB').

    Args:
        num_bytes: Raw byte count, or ``None`` if unknown.

    Returns:
        A formatted string like ``'1.23 GB'``, or ``'?'`` when unknown.
    """
    if num_bytes is None or num_bytes <= 0:
        return '?'
    for unit in ('B', 'KB', 'MB', 'GB', 'TB'):
        if num_bytes < 1024:
            return f'{num_bytes:.1f} {unit}'
        num_bytes /= 1024  # type: ignore[assignment]
    return f'{num_bytes:.1f} PB'


# ---------------------------------------------------------------------------
# Main downloader
# ---------------------------------------------------------------------------

def download_with_ytdlp(
    url: str,
    output_dir: str,
    progress_callback: Optional[Callable[[dict], None]] = None,
) -> bool:
    """Download a video at *url* using yt-dlp, saving to *output_dir*.

    Emits structured progress dicts via *progress_callback*, including:
    - ``status``        : ``'downloading'`` | ``'processing'`` | ``'completed'`` | ``'failed'``
    - ``percentage``    : 0–100 float
    - ``speed``         : human-readable string, e.g. ``'4.2 MiB/s'``
    - ``eta``           : human-readable string, e.g. ``'0:12'``
    - ``downloaded_str``: bytes downloaded so far, formatted (e.g. ``'57.3 MB'``)
    - ``total_str``     : total file size, formatted  (e.g. ``'128.4 MB'``)
    - ``filename``      : basename of the output file (populated on completion)

    Args:
        url: The video page URL.
        output_dir: Directory in which to save the file.
        progress_callback: Optional callable to receive per-tick progress dicts.

    Returns:
        ``True`` on success, ``False`` on any failure.
    """
    logger.info(f"yt-dlp: Starting download for {url}")

    # Track the final filename across hook calls
    _state: dict = {"filename": "", "total_bytes": None}

    def _hook(d: dict) -> None:
        """yt-dlp progress hook – called on every download tick."""
        status = d.get('status')

        # Capture the output filename whenever yt-dlp tells us
        if d.get('filename'):
            _state['filename'] = os.path.basename(d['filename'])

        if status == 'downloading':
            pct       = _clean_pct(d.get('_percent_str', '0.0%'))
            speed_str = _strip_ansi(d.get('_speed_str', 'N/A') or 'N/A').strip()
            eta_str   = _strip_ansi(d.get('_eta_str',   'N/A') or 'N/A').strip()

            total_bytes     = d.get('total_bytes') or d.get('total_bytes_estimate')
            downloaded_bytes= d.get('downloaded_bytes', 0)

            # Cache total so we can surface it at completion
            if total_bytes:
                _state['total_bytes'] = total_bytes

            if progress_callback:
                progress_callback({
                    'url':            url,
                    'status':         'downloading',
                    'percentage':     pct,
                    'speed':          speed_str,
                    'eta':            eta_str,
                    'downloaded_str': _fmt_bytes(downloaded_bytes),
                    'total_str':      _fmt_bytes(total_bytes),
                    'filename':       _state['filename'],
                })

        elif status == 'finished':
            if progress_callback:
                progress_callback({
                    'url':            url,
                    'status':         'processing',
                    'percentage':     100.0,
                    'speed':          'N/A',
                    'eta':            '00:00',
                    'downloaded_str': _fmt_bytes(_state.get('total_bytes')),
                    'total_str':      _fmt_bytes(_state.get('total_bytes')),
                    'filename':       _state['filename'],
                })

    ydl_opts = {
        'format':          'bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best',
        'outtmpl':         os.path.join(output_dir, '%(title)s.%(ext)s'),
        'noplaylist':      True,
        'quiet':           True,
        'progress_hooks':  [_hook],
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])

        logger.info(f"yt-dlp: Completed download for {url}")

        if progress_callback:
            progress_callback({
                'url':            url,
                'status':         'completed',
                'percentage':     100.0,
                'speed':          'N/A',
                'eta':            '00:00',
                'downloaded_str': _fmt_bytes(_state.get('total_bytes')),
                'total_str':      _fmt_bytes(_state.get('total_bytes')),
                'filename':       _state['filename'],
            })
        return True

    except Exception as exc:
        logger.error(f"yt-dlp: Download failed for {url}: {exc}")
        if progress_callback:
            progress_callback({
                'url':            url,
                'status':         'failed',
                'percentage':     0.0,
                'speed':          'N/A',
                'eta':            'N/A',
                'downloaded_str': '?',
                'total_str':      '?',
                'filename':       _state['filename'],
            })
        return False
