"""Plotrack: Blazing-fast local experiment tracking. Drop-in wandb replacement."""

from __future__ import annotations

from plotrack._config import ConfigProxy
from plotrack._run import Run
from plotrack._settings import Settings
from plotrack._video import Video

__version__ = "0.1.0"
__all__ = ["init", "log", "finish", "save", "config", "Settings", "Video", "Run"]

# Module-level mutable state (mirrors wandb's singleton pattern)
_current_run: Run | None = None
config: ConfigProxy = ConfigProxy()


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
        _current_run.finish()
        _current_run = None
