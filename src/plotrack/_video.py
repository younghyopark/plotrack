from __future__ import annotations


class Video:
    """Drop-in replacement for wandb.Video. Wraps a file path for later copying."""

    def __init__(self, path: str, format: str = "mp4", **kwargs):
        self.path = str(path)
        self.format = format
