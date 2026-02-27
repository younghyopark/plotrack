from __future__ import annotations

import json
import os
import shutil
import time
import uuid
from pathlib import Path

from plotrack._config import ConfigProxy
from plotrack._video import Video
from plotrack._writer import BackgroundWriter

# Default data root, overridable via PLOTRACK_DIR env var
_DATA_ROOT = Path(os.environ.get("PLOTRACK_DIR", Path.home() / ".plotrack"))


class Run:
    """A single experiment run. Manages storage directory and background metric writing."""

    def __init__(
        self,
        project: str = "default",
        name: str | None = None,
        config: dict | None = None,
    ):
        self.id: str = uuid.uuid4().hex[:8]
        self.project: str = project
        self.name: str = name or f"run-{self.id}"
        self.start_time: float = time.time()
        self._step: int = 0
        self._finished: bool = False

        # Create run directory structure
        self.dir: Path = _DATA_ROOT / "projects" / project / self.id
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / "metrics").mkdir(exist_ok=True)
        (self.dir / "files").mkdir(exist_ok=True)
        (self.dir / "media").mkdir(exist_ok=True)

        # Config proxy
        self.config: ConfigProxy = ConfigProxy(config)

        # Write initial metadata
        self._write_meta()

        # Start background writer
        self._writer = BackgroundWriter(self.dir / "metrics")

    def log(self, data: dict, step: int | None = None) -> None:
        """Log a dictionary of metrics at the given step."""
        if step is None:
            step = self._step
            self._step += 1
        else:
            self._step = max(self._step, step + 1)

        for key, value in data.items():
            if isinstance(value, Video):
                self._log_video(value, step)
            elif isinstance(value, (int, float)):
                self._writer.write(key, step, float(value))
            elif hasattr(value, "item"):
                # Support torch.Tensor and numpy scalar types.
                self._writer.write(key, step, float(value.item()))
            # Silently ignore unsupported types for forward compatibility

    def save(self, path: str, base_path: str | None = None) -> None:
        """Copy a file into the run's files directory."""
        src = Path(path)
        if src.exists():
            dst = self.dir / "files" / src.name
            shutil.copy2(str(src), str(dst))

    def finish(self) -> None:
        """Flush all pending writes and mark the run as finished."""
        if self._finished:
            return
        self._finished = True
        self._writer.flush_and_stop()
        self.config._save(self.dir / "config.json")
        self._write_meta(finished=True)

    def _log_video(self, video: Video, step: int) -> None:
        """Copy a video file into the run's media directory."""
        src = Path(video.path)
        if src.exists():
            dst = self.dir / "media" / f"step_{step}_{src.name}"
            shutil.copy2(str(src), str(dst))

    def _write_meta(self, finished: bool = False) -> None:
        """Write run metadata JSON."""
        meta = {
            "id": self.id,
            "project": self.project,
            "name": self.name,
            "start_time": self.start_time,
            "finished": finished,
            "finish_time": time.time() if finished else None,
        }
        (self.dir / "meta.json").write_text(json.dumps(meta))
