from __future__ import annotations

from pathlib import Path

from litestar import Litestar
from litestar.config.cors import CORSConfig
from litestar.datastructures import State
from litestar.static_files import create_static_files_router

from plotrack.server.reader import DataStore
from plotrack.server.routes import (
    compare_runs,
    delete_viewstate,
    get_config,
    get_media_file,
    get_metric,
    get_run,
    get_viewstate,
    list_media,
    list_metric_keys,
    list_projects,
    list_runs,
    put_viewstate,
    set_run_color,
)
from plotrack.server.sse import sse_run

_STATIC_DIR = Path(__file__).parent / "static"


def create_app(data_dir: Path | None = None) -> Litestar:
    """Create the Litestar application."""
    store = DataStore(data_dir or Path.home() / ".plotrack")

    route_handlers = [
        list_projects,
        list_runs,
        get_run,
        set_run_color,
        get_config,
        list_metric_keys,
        get_metric,
        list_media,
        get_media_file,
        compare_runs,
        sse_run,
        get_viewstate,
        put_viewstate,
        delete_viewstate,
    ]

    # Add static file serving if frontend is built
    if _STATIC_DIR.exists() and (_STATIC_DIR / "index.html").exists():
        static_router = create_static_files_router(
            path="/",
            directories=[_STATIC_DIR],
            html_mode=True,
        )
        route_handlers.append(static_router)

    app = Litestar(
        route_handlers=route_handlers,
        state=State({"store": store}),
        cors_config=CORSConfig(allow_origins=["*"]),
    )
    return app
