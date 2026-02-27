from __future__ import annotations

import json
from pathlib import Path


class ConfigProxy:
    """wandb.config-compatible proxy. Supports .update(dict) and attribute access."""

    def __init__(self, initial: dict | None = None):
        object.__setattr__(self, "_data", dict(initial or {}))

    def update(self, d: dict) -> None:
        self._data.update(d)

    def _save(self, path: Path) -> None:
        path.write_text(json.dumps(self._data, default=str, indent=2))

    def __getattr__(self, name: str):
        try:
            return object.__getattribute__(self, "_data")[name]
        except KeyError:
            raise AttributeError(name)

    def __setattr__(self, name: str, value):
        self._data[name] = value

    def __repr__(self):
        return f"ConfigProxy({self._data})"
