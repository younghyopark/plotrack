"""Plotrack: Blazing-fast local experiment tracking. Drop-in wandb replacement."""

from __future__ import annotations

import json
import os
import socket
import sys
from pathlib import Path

from plotrack._config import ConfigProxy
from plotrack._run import Run
from plotrack._settings import Settings
from plotrack._video import Video

__version__ = "0.1.0"
__all__ = ["init", "log", "finish", "save", "config", "Settings", "Video", "Run"]

# Module-level mutable state (mirrors wandb's singleton pattern)
_current_run: Run | None = None
config: ConfigProxy = ConfigProxy()

# --- pretty printing helpers ---

_BOLD = "\033[1m"
_DIM = "\033[2m"
_GREEN = "\033[32m"
_CYAN = "\033[36m"
_RESET = "\033[0m"


def _color_enabled() -> bool:
    return hasattr(sys.stderr, "isatty") and sys.stderr.isatty()


_YELLOW = "\033[33m"

_PLOTRACK_DIR = Path(os.environ.get("PLOTRACK_DIR", Path.home() / ".plotrack"))
_SERVER_JSON = _PLOTRACK_DIR / "server.json"


def _pprint(msg: str) -> None:
    """Print a styled message to stderr (keeps stdout clean for piping)."""
    if _color_enabled():
        sys.stderr.write(msg + "\n")
    else:
        # Strip ANSI codes for non-TTY
        import re
        sys.stderr.write(re.sub(r"\033\[[0-9;]*m", "", msg) + "\n")


def _check_server_status() -> None:
    """Print whether the dashboard server is reachable."""
    try:
        info = json.loads(_SERVER_JSON.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        _pprint(f"  {_DIM}Server:{_RESET}   {_YELLOW}not running{_RESET} {_DIM}(run `plotrack start` to launch dashboard){_RESET}")
        return

    pid = info.get("pid")
    port = info.get("port", 8585)
    host = info.get("host", "0.0.0.0")

    # Check if process is alive
    try:
        os.kill(pid, 0)
    except (OSError, ProcessLookupError, TypeError):
        _pprint(f"  {_DIM}Server:{_RESET}   {_YELLOW}not running{_RESET} {_DIM}(run `plotrack start` to launch dashboard){_RESET}")
        return

    display_host = socket.getfqdn() if host == "0.0.0.0" else host
    url = f"http://{display_host}:{port}"
    _pprint(f"  {_DIM}Server:{_RESET}   {_GREEN}running{_RESET} {_DIM}at{_RESET} {_CYAN}{url}{_RESET}")


def init(
    project: str = "default",
    entity: str | None = None,  # Accepted for wandb compat, ignored (local-only)
    name: str | None = None,
    config: dict | None = None,
    settings: Settings | None = None,
    **kwargs,  # Absorb any other wandb kwargs silently
) -> Run:
    """Initialize a new run. Drop-in replacement for wandb.init()."""
    global _current_run
    import plotrack

    if _current_run is not None:
        _current_run.finish()

    _current_run = Run(project=project, name=name, config=config)
    plotrack.config = _current_run.config

    _pprint(f"{_BOLD}plotrack{_RESET} {_DIM}v{__version__}{_RESET} {_GREEN}initialized{_RESET}")
    _pprint(f"  {_DIM}Project:{_RESET}  {_current_run.project}")
    _pprint(f"  {_DIM}Run:{_RESET}      {_current_run.name} {_DIM}({_current_run.id}){_RESET}")
    _pprint(f"  {_DIM}Data:{_RESET}     {_current_run.dir}")
    _pprint(f"  {_DIM}Logging:{_RESET}  {_CYAN}active{_RESET}")
    _check_server_status()
    _pprint("")

    return _current_run


def log(data: dict, step: int | None = None, **kwargs) -> None:
    """Log metrics. Drop-in replacement for wandb.log()."""
    if _current_run is None:
        raise RuntimeError("Call plotrack.init() before plotrack.log()")
    _current_run.log(data, step=step)


def save(path: str, base_path: str | None = None, **kwargs) -> None:
    """Save a file as an artifact. Drop-in replacement for wandb.save()."""
    if _current_run is None:
        raise RuntimeError("Call plotrack.init() before plotrack.save()")
    _current_run.save(path, base_path=base_path)


def finish() -> None:
    """Finish the current run. Drop-in replacement for wandb.finish()."""
    global _current_run
    if _current_run is not None:
        run = _current_run
        run.finish()
        _current_run = None
        _pprint(f"{_BOLD}plotrack{_RESET} run {_DIM}{run.name}{_RESET} {_GREEN}finished{_RESET}")
