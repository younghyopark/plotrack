from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
from pathlib import Path

_PLOTRACK_DIR = Path(os.environ.get("PLOTRACK_DIR", Path.home() / ".plotrack"))
_SERVER_JSON = _PLOTRACK_DIR / "server.json"
_SERVER_LOG = _PLOTRACK_DIR / "server.log"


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
    _PLOTRACK_DIR.mkdir(parents=True, exist_ok=True)

    # Check if already running
    info = _read_server_info()
    if info and _is_pid_alive(info["pid"]):
        print(f"Server already running (PID {info['pid']})")
        _print_url(info)
        return

    port = args.port
    host = args.host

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

    info = {"pid": proc.pid, "port": port, "host": host}
    _SERVER_JSON.write_text(json.dumps(info))

    print(f"Plotrack server started (PID {proc.pid})")
    _print_url(info)

    if not args.no_open:
        import webbrowser
        webbrowser.open(f"http://localhost:{port}")


def _cmd_stop(args):
    info = _read_server_info()
    if not info:
        print("No server running.")
        return

    pid = info["pid"]
    if _is_pid_alive(pid):
        os.kill(pid, signal.SIGTERM)
        print(f"Server stopped (PID {pid}).")
    else:
        print("Server was not running.")

    _SERVER_JSON.unlink(missing_ok=True)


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
