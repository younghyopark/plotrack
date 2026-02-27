from __future__ import annotations

import json
import struct
import threading
from collections import deque
from pathlib import Path
from typing import BinaryIO

# Binary format: 16 bytes per data point
# | int64 step (8 bytes, little-endian) | float64 value (8 bytes, little-endian) |
_POINT_STRUCT = struct.Struct("<qd")
POINT_SIZE = 16

_FLUSH_INTERVAL = 0.1  # 100ms


def _sanitize_key(key: str) -> str:
    """Convert metric key to safe filename. 'Loss/value_loss' -> 'Loss__value_loss'."""
    return key.replace("/", "__").replace(" ", "_").replace("\\", "__")


class BackgroundWriter:
    """Accumulates metric data points in a deque (lock-free append via GIL)
    and flushes them to per-key binary files on a background daemon thread.

    The training loop's hot path is a single deque.append() call (~50ns).
    """

    def __init__(self, metrics_dir: Path):
        self._metrics_dir = metrics_dir
        # Lock-free queue: deque.append() is atomic under CPython GIL
        self._queue: deque[tuple[str, int, float]] = deque()
        self._stop_event = threading.Event()
        self._files: dict[str, BinaryIO] = {}
        self._key_mapping: dict[str, str] = {}

        # Load existing key mapping if resuming
        self._mapping_path = metrics_dir / "keys.json"
        if self._mapping_path.exists():
            self._key_mapping = json.loads(self._mapping_path.read_text())

        # Start background flush thread
        self._thread = threading.Thread(target=self._flush_loop, daemon=True)
        self._thread.start()

    def write(self, key: str, step: int, value: float) -> None:
        """Enqueue a single data point. Called from the training thread.
        This is the hot path: a single deque.append(), ~50ns, no lock."""
        self._queue.append((key, step, value))

    def _flush_loop(self) -> None:
        """Background loop that periodically drains the queue and writes to disk."""
        while not self._stop_event.wait(timeout=_FLUSH_INTERVAL):
            self._flush()

    def _flush(self) -> None:
        """Drain all pending items from the queue and write to binary files."""
        # Drain queue into per-key batches
        batches: dict[str, list[tuple[int, float]]] = {}
        while True:
            try:
                key, step, value = self._queue.popleft()
            except IndexError:
                break
            if key not in batches:
                batches[key] = []
            batches[key].append((step, value))

        if not batches:
            return

        # Write each batch to its binary file
        new_keys = False
        for key, points in batches.items():
            if key not in self._key_mapping:
                filename = f"{_sanitize_key(key)}.bin"
                self._key_mapping[key] = filename
                new_keys = True

            f = self._get_file(key)
            # Pack all points into a single buffer, then write once
            buf = bytearray(len(points) * POINT_SIZE)
            for i, (step, value) in enumerate(points):
                _POINT_STRUCT.pack_into(buf, i * POINT_SIZE, step, value)
            f.write(buf)
            f.flush()

        # Update key mapping if we saw new keys
        if new_keys:
            self._mapping_path.write_text(json.dumps(self._key_mapping))

    def _get_file(self, key: str) -> BinaryIO:
        """Get or open the binary file for a given metric key."""
        if key not in self._files:
            filename = self._key_mapping[key]
            path = self._metrics_dir / filename
            self._files[key] = open(path, "ab")
        return self._files[key]

    def flush_and_stop(self) -> None:
        """Signal the background thread to stop, flush remaining data, close files."""
        self._stop_event.set()
        self._thread.join(timeout=5.0)
        self._flush()  # Final flush
        for f in self._files.values():
            f.close()
        self._files.clear()
