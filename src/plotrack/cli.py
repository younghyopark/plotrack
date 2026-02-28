from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from plotrack import __version__

_PLOTRACK_DIR = Path(os.environ.get("PLOTRACK_DIR", Path.home() / ".plotrack"))
_SERVER_JSON = _PLOTRACK_DIR / "server.json"
_SERVER_LOG = _PLOTRACK_DIR / "server.log"

# --- pretty printing ---

_BOLD = "\033[1m"
_DIM = "\033[2m"
_GREEN = "\033[32m"
_CYAN = "\033[36m"
_YELLOW = "\033[33m"
_RED = "\033[31m"
_RESET = "\033[0m"


def _banner():
    print()
    print(f"  {_BOLD}PloTrack{_RESET} {_DIM}v{__version__}{_RESET}")
    print(f"  {_DIM}Blazing-fast local experiment tracking{_RESET}")
    print()


def _is_pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except (OSError, ProcessLookupError):
        return False


def _read_server_info() -> dict | None:
    if not _SERVER_JSON.exists():
        return None
    try:
        return json.loads(_SERVER_JSON.read_text())
    except Exception:
        return None


# --- commands ---

def _cmd_start(args):
    _banner()

    _PLOTRACK_DIR.mkdir(parents=True, exist_ok=True)
    data_dir = Path(args.data_dir) if args.data_dir else _PLOTRACK_DIR

    # Check if already running
    info = _read_server_info()
    if info and _is_pid_alive(info["pid"]):
        print(f"  {_YELLOW}Server already running{_RESET} {_DIM}(PID {info['pid']}){_RESET}")
        _print_url(info)
        print()
        return

    port = args.port
    host = args.host

    print(f"  {_DIM}Data directory:{_RESET}  {data_dir}")
    print(f"  {_DIM}Server log:{_RESET}      {_SERVER_LOG}")
    print()

    cmd = [sys.executable, "-m", "plotrack.server", "--port", str(port), "--host", host]
    if args.data_dir:
        cmd += ["--data-dir", args.data_dir]

    log = open(_SERVER_LOG, "w")
    proc = subprocess.Popen(
        cmd,
        stdout=log,
        stderr=log,
        start_new_session=True,
    )

    # Brief wait to check the process started OK
    time.sleep(0.3)
    if proc.poll() is not None:
        print(f"  {_RED}Server failed to start.{_RESET} Check logs: {_SERVER_LOG}")
        print()
        return

    info = {"pid": proc.pid, "port": port, "host": host}
    _SERVER_JSON.write_text(json.dumps(info))

    print(f"  {_GREEN}Server started{_RESET} {_DIM}(PID {proc.pid}){_RESET}")
    _print_url(info)
    print()

    if not args.no_open:
        import webbrowser
        webbrowser.open(f"http://localhost:{port}")


def _cmd_stop(args):
    _banner()

    info = _read_server_info()
    if not info:
        print(f"  {_DIM}No server running.{_RESET}")
        print()
        return

    pid = info["pid"]
    if _is_pid_alive(pid):
        os.kill(pid, signal.SIGTERM)
        print(f"  {_GREEN}Server stopped{_RESET} {_DIM}(PID {pid}){_RESET}")
    else:
        print(f"  {_DIM}Server was not running.{_RESET}")

    _SERVER_JSON.unlink(missing_ok=True)
    print()


def _cmd_status(args):
    info = _read_server_info()
    if not info:
        print("Server is not running.")
        return

    if _is_pid_alive(info["pid"]):
        print(f"Server is running (PID {info['pid']}).")
        _print_url(info)
    else:
        print("Server is not running (stale PID file).")
        _SERVER_JSON.unlink(missing_ok=True)


def _print_url(info: dict):
    host = info.get("host", "0.0.0.0")
    display_host = socket.getfqdn() if host == "0.0.0.0" else host
    print(f"  Dashboard: http://{display_host}:{info['port']}")


def _cmd_ls(args):
    from plotrack.server.reader import DataStore

    store = DataStore(_PLOTRACK_DIR)

    if args.project is None:
        projects = store.list_projects()
        if not projects:
            print("No projects found. Start logging with plotrack.init()!")
            return
        print(f"{'Project':<30s}  {'Runs':>6s}")
        print("-" * 40)
        for p in projects:
            print(f"  {p['name']:<30s}  {p['run_count']:>4d}")
    else:
        runs = store.list_runs(args.project)
        if not runs:
            print(f"No runs found in project '{args.project}'.")
            return
        print(f"{'ID':<10s}  {'Name':<30s}  {'Status':<10s}")
        print("-" * 55)
        for r in runs:
            status = "done" if r.get("finished") else "running"
            print(f"  {r['id']:<10s}  {r['name']:<30s}  [{status}]")


def main():
    parser = argparse.ArgumentParser(prog="plotrack", description="Blazing-fast local experiment tracker")
    subparsers = parser.add_subparsers(dest="command")

    # start command
    start_parser = subparsers.add_parser("start", help="Start the dashboard server (background)")
    start_parser.add_argument("--port", type=int, default=8585)
    start_parser.add_argument("--host", type=str, default="0.0.0.0")
    start_parser.add_argument("--data-dir", type=str, default=None)
    start_parser.add_argument("--no-open", action="store_true", help="Don't open browser automatically")

    # stop command
    subparsers.add_parser("stop", help="Stop the dashboard server")

    # status command
    subparsers.add_parser("status", help="Check if the dashboard server is running")

    # ls command
    ls_parser = subparsers.add_parser("ls", help="List projects and runs")
    ls_parser.add_argument("project", nargs="?", default=None)

    args = parser.parse_args()

    if args.command == "start":
        _cmd_start(args)
    elif args.command == "stop":
        _cmd_stop(args)
    elif args.command == "status":
        _cmd_status(args)
    elif args.command == "ls":
        _cmd_ls(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
