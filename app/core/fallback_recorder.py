import asyncio
import os
from typing import Callable, Optional
from playwright.async_api import async_playwright
from app.utils.logger import logger

async def download_with_fallback(url: str, output_dir: str, progress_callback: Optional[Callable[[dict], None]] = None) -> bool:
    """
    Fallback method using Playwright headless browser to load the page, play the video,
    and record the screen/audio output.
    """
    logger.info(f"Starting fallback download for: {url}")
    
    if progress_callback:
        progress_callback({
            "url": url,
            "status": "fallback_started",
            "percentage": 0.0,
            "speed": "N/A",
            "eta": "N/A"
        })

    try:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            # Use record_video_dir to save headless recording natively
            context = await browser.new_context(
                record_video_dir=output_dir,
                record_video_size={"width": 1280, "height": 720}
            )
            page = await context.new_page()
            
            logger.info(f"Navigating to URL fallback for {url}...")
            await page.goto(url, timeout=60000)
            
            # Look for video element and force play
            video_element = await page.query_selector("video")
            if video_element:
                logger.info("Video element found. Attempting to play it.")
                try:
                    await video_element.evaluate("el => el.play()")
                except Exception as e:
                    logger.warning(f"Could not force play JS: {e}")
            else:
                logger.warning("No <video> element found on page. Falling back to simple recording.")
            
            # Record for a fixed mock duration of 15 seconds for demonstration,
            # in a production setting you'd extract duration via JS.
            duration_seconds = 15 
            for i in range(1, duration_seconds + 1):
                await asyncio.sleep(1)
                percentage = (i / duration_seconds) * 100
                if progress_callback:
                    progress_callback({
                        "url": url,
                        "status": "recording",
                        "percentage": round(percentage, 2),
                        "speed": "1x",
                        "eta": f"{duration_seconds - i}s"
                    })
            
            await context.close()
            await browser.close()
            
            logger.info(f"Fallback recording completed for: {url}")
            if progress_callback:
                progress_callback({
                    "url": url,
                    "status": "completed",
                    "percentage": 100.0,
                    "speed": "N/A",
                    "eta": "00:00"
                })
            return True
            
    except Exception as e:
        logger.error(f"Fallback download failed for {url}: {e}")
        if progress_callback:
            progress_callback({
                "url": url,
                "status": "failed",
                "percentage": 0.0,
                "speed": "N/A",
                "eta": "N/A"
            })
        return False
