from __future__ import annotations

import json
import mmap
from pathlib import Path

import numpy as np

# Must match _writer.py
_POINT_DTYPE = np.dtype([("step", "<i8"), ("value", "<f8")])  # 16 bytes
_POINT_SIZE = 16


class DataStore:
    """Reads plotrack data from disk. Uses mmap for zero-copy metric reads."""

    def __init__(self, root: Path):
        self.root = root / "projects"
        self._viewstate_dir = root / "viewstate"

    # -- View state persistence --

    @staticmethod
    def _sanitize_key(key: str) -> str:
        """Sanitize a viewstate key for use as a filename."""
        return key.replace("::", "__").replace("/", "_")

    def read_viewstate(self, key: str) -> dict | list | None:
        path = self._viewstate_dir / (self._sanitize_key(key) + ".json")
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text())
        except (json.JSONDecodeError, OSError):
            return None

    def write_viewstate(self, key: str, data) -> None:
        self._viewstate_dir.mkdir(parents=True, exist_ok=True)
        path = self._viewstate_dir / (self._sanitize_key(key) + ".json")
        path.write_text(json.dumps(data))

    def delete_viewstate(self, key: str) -> None:
        path = self._viewstate_dir / (self._sanitize_key(key) + ".json")
        path.unlink(missing_ok=True)

    def list_projects(self) -> list[dict]:
        if not self.root.exists():
            return []
        projects = []
        for proj_dir in sorted(self.root.iterdir()):
            if not proj_dir.is_dir():
                continue
            run_dirs = [r for r in proj_dir.iterdir() if r.is_dir()]
            if not run_dirs:
                continue
            latest_time = 0.0
            for r in run_dirs:
                meta = self._read_meta(r)
                if meta:
                    latest_time = max(latest_time, meta.get("start_time", 0))
            projects.append({
                "name": proj_dir.name,
                "run_count": len(run_dirs),
                "latest_run_time": latest_time,
            })
        return projects

    def list_runs(self, project: str) -> list[dict]:
        proj_dir = self.root / project
        if not proj_dir.exists():
            return []
        runs = []
        for run_dir in proj_dir.iterdir():
            if not run_dir.is_dir():
                continue
            meta = self._read_meta(run_dir)
            if meta:
                meta["metric_keys"] = self._list_metric_keys(run_dir)
                meta["last_log_time"] = self._last_metric_mtime(run_dir)
                runs.append(meta)
        runs.sort(key=lambda r: r.get("start_time", 0), reverse=True)
        return runs

    def get_run(self, project: str, run_id: str) -> dict | None:
        run_dir = self.root / project / run_id
        meta = self._read_meta(run_dir)
        if meta:
            meta["metric_keys"] = self._list_metric_keys(run_dir)
        return meta

    def set_run_color(self, project: str, run_id: str, color: str | None) -> None:
        """Persist a custom color into the run's meta.json."""
        run_dir = self.root / project / run_id
        meta_path = run_dir / "meta.json"
        if not meta_path.exists():
            return
        try:
            meta = json.loads(meta_path.read_text())
        except (json.JSONDecodeError, OSError):
            return
        if color:
            meta["color"] = color
        else:
            meta.pop("color", None)
        meta_path.write_text(json.dumps(meta))

    def get_config(self, project: str, run_id: str) -> dict:
        config_path = self.root / project / run_id / "config.json"
        if config_path.exists():
            return json.loads(config_path.read_text())
        return {}

    def list_metric_keys(self, project: str, run_id: str) -> list[str]:
        run_dir = self.root / project / run_id
        return self._list_metric_keys(run_dir)

    def read_metric(
        self, project: str, run_id: str, key: str, max_points: int = 2000
    ) -> dict:
        run_dir = self.root / project / run_id
        keys_map = self._read_keys_map(run_dir)
        filename = keys_map.get(key)
        if not filename:
            return {"key": key, "steps": [], "values": []}

        bin_path = run_dir / "metrics" / filename
        if not bin_path.exists():
            return {"key": key, "steps": [], "values": []}

        data = self._mmap_read(bin_path)
        if len(data) == 0:
            return {"key": key, "steps": [], "values": []}

        # Sort by step to handle out-of-order writes
        data = data[np.argsort(data["step"])]

        if len(data) > max_points:
            data = _lttb_downsample(data, max_points)

        return {
            "key": key,
            "steps": data["step"].tolist(),
            "values": data["value"].tolist(),
        }

    def read_metric_since(
        self, project: str, run_id: str, key: str, byte_offset: int
    ) -> tuple[list[dict], int]:
        """Read new metric points since the given byte offset.
        Returns (list of {s, v} dicts, new_byte_offset)."""
        run_dir = self.root / project / run_id
        keys_map = self._read_keys_map(run_dir)
        filename = keys_map.get(key)
        if not filename:
            return [], byte_offset

        bin_path = run_dir / "metrics" / filename
        if not bin_path.exists():
            return [], byte_offset

        file_size = bin_path.stat().st_size
        usable_size = (file_size // _POINT_SIZE) * _POINT_SIZE
        if usable_size <= byte_offset:
            return [], byte_offset

        n_new = (usable_size - byte_offset) // _POINT_SIZE
        with open(bin_path, "rb") as f:
            f.seek(byte_offset)
            raw = f.read(n_new * _POINT_SIZE)

        points = []
        for i in range(n_new):
            offset = i * _POINT_SIZE
            step = int.from_bytes(raw[offset : offset + 8], "little", signed=True)
            value_bytes = raw[offset + 8 : offset + 16]
            import struct
            value = struct.unpack("<d", value_bytes)[0]
            points.append({"s": step, "v": value})

        return points, usable_size

    def list_media(self, project: str, run_id: str) -> list[str]:
        media_dir = self.root / project / run_id / "media"
        if not media_dir.exists():
            return []
        return sorted(f.name for f in media_dir.iterdir() if f.is_file())

    def get_media_path(self, project: str, run_id: str, filename: str) -> Path | None:
        path = self.root / project / run_id / "media" / filename
        return path if path.exists() else None

    def list_files(self, project: str, run_id: str) -> list[str]:
        files_dir = self.root / project / run_id / "files"
        if not files_dir.exists():
            return []
        return sorted(f.name for f in files_dir.iterdir() if f.is_file())

    # -- Internal helpers --

    def _mmap_read(self, path: Path) -> np.ndarray:
        """Memory-map a binary metric file and return as structured numpy array."""
        size = path.stat().st_size
        n_points = size // _POINT_SIZE
        usable_size = n_points * _POINT_SIZE

        if usable_size == 0:
            return np.array([], dtype=_POINT_DTYPE)

        with open(path, "rb") as f:
            mm = mmap.mmap(f.fileno(), usable_size, access=mmap.ACCESS_READ)
            data = np.frombuffer(mm, dtype=_POINT_DTYPE, count=n_points).copy()
            mm.close()
        return data

    def _read_meta(self, run_dir: Path) -> dict | None:
        meta_path = run_dir / "meta.json"
        if meta_path.exists():
            try:
                return json.loads(meta_path.read_text())
            except (json.JSONDecodeError, OSError):
                return None
        return None

    def _read_keys_map(self, run_dir: Path) -> dict:
        keys_path = run_dir / "metrics" / "keys.json"
        if keys_path.exists():
            try:
                return json.loads(keys_path.read_text())
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _list_metric_keys(self, run_dir: Path) -> list[str]:
        return list(self._read_keys_map(run_dir).keys())

    def _last_metric_mtime(self, run_dir: Path) -> float | None:
        metrics_dir = run_dir / "metrics"
        if not metrics_dir.exists():
            return None
        latest = 0.0
        for f in metrics_dir.iterdir():
            if f.suffix == ".bin":
                try:
                    mt = f.stat().st_mtime
                    if mt > latest:
                        latest = mt
                except OSError:
                    continue
        return latest if latest > 0 else None


def _lttb_downsample(data: np.ndarray, target_n: int) -> np.ndarray:
    """Largest-Triangle-Three-Buckets downsampling (vectorized inner loop).
    Preserves visual shape while reducing point count. O(n)."""
    n = len(data)
    if n <= target_n:
        return data

    steps = data["step"].astype(np.float64)
    values = data["value"]

    indices = np.empty(target_n, dtype=np.int64)
    indices[0] = 0
    indices[-1] = n - 1

    bucket_size = (n - 2) / (target_n - 2)
    a = 0

    for i in range(1, target_n - 1):
        # Next bucket boundaries
        next_start = int(i * bucket_size) + 1
        next_end = min(int((i + 1) * bucket_size) + 1, n)

        # Average of next bucket (vectorized)
        avg_step = np.mean(steps[next_start:next_end])
        avg_val = np.mean(values[next_start:next_end])

        # Current bucket boundaries
        bucket_start = int((i - 1) * bucket_size) + 1
        bucket_end = min(int(i * bucket_size) + 1, n)

        # Vectorized triangle area calculation for current bucket
        a_step = steps[a]
        a_val = values[a]
        bucket_steps = steps[bucket_start:bucket_end]
        bucket_vals = values[bucket_start:bucket_end]

        areas = np.abs(
            (a_step - avg_step) * (bucket_vals - a_val)
            - (a_step - bucket_steps) * (avg_val - a_val)
        )
        max_idx = bucket_start + int(np.argmax(areas))

        indices[i] = max_idx
        a = max_idx

    return data[indices]
