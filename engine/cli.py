"""`uv run play`: build the page if needed, start the server and open the browser."""

import argparse
import logging
import shutil
import socket
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

import uvicorn

from .api.app import create_app
from .paths import REPO, WEB_DIST, default_data_folder

HOST = "127.0.0.1"
WEB = REPO / "web"


def main() -> None:
    parser = argparse.ArgumentParser(prog="play", description="Play a story in your browser.")
    parser.add_argument("--port", type=int, default=8420)
    parser.add_argument("--no-browser", action="store_true", help="don't open the page")
    options = parser.parse_args()
    url = f"http://{HOST}:{options.port}"

    with socket.socket() as probe:
        if probe.connect_ex((HOST, options.port)) == 0:
            sys.exit(
                f"Port {options.port} is already in use. If the app is running, open {url}\n"
                "Otherwise choose another port, for example: uv run play --port 8421"
            )
    if page_is_stale():
        build_page()

    logging.getLogger("asyncio").addFilter(not_a_closed_tab)
    data = default_data_folder()
    app = create_app(data)
    print(f"\n  Playing at    {url}")
    print(f"  Stories in    {data.stories}")
    print(f"  Key file      {data.config}")
    print("  Press Ctrl+C to stop. Everything is saved as you go.\n", flush=True)
    if not options.no_browser:
        threading.Timer(1.0, webbrowser.open, [url]).start()
    uvicorn.run(app, host=HOST, port=options.port, log_level="warning", timeout_graceful_shutdown=2)


def not_a_closed_tab(record: logging.LogRecord) -> bool:
    """On Windows, asyncio reports every page that closes mid-reply as an error. It isn't one."""
    return not (record.exc_info and isinstance(record.exc_info[1], ConnectionResetError))


def page_is_stale() -> bool:
    built = WEB_DIST / "index.html"
    if not built.is_file():
        return True
    sources = [
        *(WEB / "src").rglob("*"),
        REPO / "docs" / "guide.md",
        WEB / "index.html",
        WEB / "package-lock.json",
    ]
    return max(path.stat().st_mtime for path in sources) > built.stat().st_mtime


def packages_are_stale(web: Path) -> bool:
    """True before the first install, and after an update that changed the packages."""
    installed = web / "node_modules" / ".package-lock.json"
    wanted = web / "package-lock.json"
    return not installed.is_file() or wanted.stat().st_mtime > installed.stat().st_mtime


def build_page() -> None:
    npm = shutil.which("npm")
    if npm is None:
        sys.exit("Node.js is needed to build the page. Install it from https://nodejs.org")
    print("Building the page. This only happens after an update.", flush=True)
    if packages_are_stale(WEB):
        _run([npm, "ci", "--no-audit", "--no-fund"], WEB)
    _run([npm, "run", "--silent", "build"], WEB)


def _run(command: list[str], folder: Path) -> None:
    if subprocess.run(command, cwd=folder).returncode != 0:
        sys.exit("The page couldn't be built. The messages above say why.")


if __name__ == "__main__":
    main()
