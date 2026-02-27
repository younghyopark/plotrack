from __future__ import annotations


class Settings:
    """Drop-in replacement for wandb.Settings. Accepts and ignores all kwargs."""

    def __init__(self, **kwargs):
        for k, v in kwargs.items():
            setattr(self, k, v)
