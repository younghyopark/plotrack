# PloTrack

Blazing-fast local experiment tracking. Drop-in wandb replacement.

Think of it as:
- **100x faster wandb**, running entirely locally
- **A modernized, feature-rich TensorBoard**

PloTrack logs metrics with ~50ns overhead per call using a lock-free background writer, stores everything locally in compact binary files, and serves a live dashboard with real-time streaming updates.

## Features

- **wandb-compatible API** — `init()`, `log()`, `finish()`, `save()` work as expected
- **Lock-free metric writing** — background thread flushes to disk every 100ms, no contention in the training loop
- **Live dashboard** — Svelte frontend with real-time SSE updates, interactive charts (uPlot), drag-and-drop layout
- **Smart downsampling** — LTTB algorithm preserves visual shape while keeping charts responsive
- **Memory-mapped reads** — zero-copy data access for fast dashboard loading
- **Local-only** — no cloud, no auth, no config. All data stays on your machine

## Installation

```bash
# Client only (for logging metrics)
pip install plotrack

# With dashboard server
pip install plotrack[server]
```

## Quick Start

```python
import plotrack as wandb

wandb.init(project="my-project", name="experiment-1", config={"lr": 1e-3})

for step in range(1000):
    loss = train_step()
    wandb.log({"loss": loss, "lr": scheduler.get_lr()}, step=step)

wandb.finish()
```

```bash
# Launch the dashboard
plotrack start
```

## CLI

```bash
plotrack start              # Start dashboard (default: port 8585)
plotrack start --port 9000  # Custom port
plotrack stop               # Stop server
plotrack status             # Check if server is running
plotrack ls                 # List projects
plotrack ls my-project      # List runs in a project
```

## Data Storage

All data is stored under `~/.plotrack/` (override with `PLOTRACK_DIR` env var):

```
~/.plotrack/projects/<project>/<run-id>/
  meta.json          # Run metadata
  config.json        # Config snapshot
  metrics/           # Binary metric files (16 bytes per point)
  files/             # Saved artifacts
  media/             # Videos and images
```

## Tech Stack

- **Backend:** Python 3.10+, Litestar, Uvicorn
- **Frontend:** Svelte, Vite, uPlot
- **Storage:** Binary files + JSON metadata

## Development

```bash
# Backend
pip install -e ".[server]"
plotrack start

# Frontend
cd frontend
npm install
npm run dev    # Dev server with hot reload
npm run build  # Build to src/plotrack/server/static/
```

## License

MIT
