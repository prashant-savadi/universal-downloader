"""
main.py – Entry point and argument parsing for Universal Downloader.

Usage (Web UI – default):
    python -m app.main [--output PATH] [--workers N]

Usage (Headless CLI):
    python -m app.main --no-gui urls.json [--output PATH] [--workers N]
"""
import argparse
import os

from app.utils.logger import logger


def _positive_int(value: str) -> int:
    """Argparse type validator: ensures the value is a positive integer."""
    ivalue = int(value)
    if ivalue <= 0:
        raise argparse.ArgumentTypeError(f"Workers must be a positive integer, got {value}.")
    return ivalue


def main() -> None:
    """Parse CLI arguments and dispatch to the correct runtime mode."""
    cpu_cores = os.cpu_count() or 4
    default_workers = min(32, cpu_cores * 2)

    parser = argparse.ArgumentParser(
        prog="universal-downloader",
        description="Resilient parallel video downloader – Web UI or headless CLI.",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "--no-gui",
        metavar="PATH_TO_JSON",
        type=str,
        default=None,
        help=(
            "Run in headless CLI mode.\n"
            "Provide the path to a JSON file: {\"urls\": [\"http...\", ...]}"
        ),
    )
    parser.add_argument(
        "--output",
        metavar="PATH",
        type=str,
        default=os.path.join(os.getcwd(), "app", "downloads"),
        help="Output directory for downloaded files.\n(default: ./app/downloads/)",
    )
    parser.add_argument(
        "--workers",
        metavar="N",
        type=_positive_int,
        default=default_workers,
        help=(
            f"Maximum parallel download threads.\n"
            f"(default: {default_workers} – derived from cpu_count × 2)"
        ),
    )
    parser.add_argument(
        "--port",
        metavar="PORT",
        type=int,
        default=8000,
        help="Port for the Web UI server. (default: 8000)",
    )

    args = parser.parse_args()
    output_dir = os.path.abspath(args.output)

    if args.no_gui:
        logger.info(
            f"Mode: Headless CLI | JSON: {args.no_gui} | "
            f"Output: {output_dir} | Workers: {args.workers}"
        )
        from app.cli.headless import run_headless
        run_headless(args.no_gui, output_dir, max_workers=args.workers)

    else:
        logger.info(
            f"Mode: Web UI | Output: {output_dir} | "
            f"Workers: {args.workers} | Port: {args.port}"
        )
        os.environ["UD_OUTPUT_DIR"] = output_dir
        os.environ["UD_MAX_WORKERS"] = str(args.workers)
        from app.api.server import run_server
        run_server(port=args.port)


if __name__ == "__main__":
    main()
