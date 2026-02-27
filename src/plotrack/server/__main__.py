"""Allow running server with `python -m plotrack.server`."""
import argparse
import uvicorn
from pathlib import Path
from plotrack.server.app import create_app

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, default=8585)
parser.add_argument("--host", type=str, default="0.0.0.0")
parser.add_argument("--data-dir", type=str, default=None)
args = parser.parse_args()

data_dir = Path(args.data_dir) if args.data_dir else None
app = create_app(data_dir)
uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
