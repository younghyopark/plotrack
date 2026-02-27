from __future__ import annotations

import asyncio
from pathlib import Path
from typing import AsyncIterator


async def watch_directory(path: Path) -> AsyncIterator[set[Path]]:
    """Watch a directory for file changes using watchfiles (inotify on Linux).

    Yields sets of changed file paths. Falls back to polling if watchfiles
    is not available.
    """
    try:
        from watchfiles import awatch, Change

        async for changes in awatch(path, step=50):  # 50ms polling step
            changed_paths = set()
            for change_type, change_path in changes:
                if change_type in (Change.modified, Change.added):
                    changed_paths.add(Path(change_path))
            if changed_paths:
                yield changed_paths
    except ImportError:
        # Fallback: poll every 200ms
        known_sizes: dict[Path, int] = {}
        while True:
            await asyncio.sleep(0.2)
            changed = set()
            if not path.exists():
                continue
            for f in path.rglob("*.bin"):
                size = f.stat().st_size
                if known_sizes.get(f) != size:
                    known_sizes[f] = size
                    changed.add(f)
            if changed:
                yield changed
