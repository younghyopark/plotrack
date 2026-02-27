from __future__ import annotations

from litestar import get, put, delete, Request
from litestar.exceptions import NotFoundException
from litestar.response import File

from plotrack.server.reader import DataStore


def _store(request: Request) -> DataStore:
    return request.app.state["store"]


@get("/api/projects")
async def list_projects(request: Request) -> list[dict]:
    return _store(request).list_projects()


@get("/api/projects/{project:str}/runs")
async def list_runs(request: Request, project: str) -> list[dict]:
    return _store(request).list_runs(project)


@get("/api/runs/{project:str}/{run_id:str}")
async def get_run(request: Request, project: str, run_id: str) -> dict:
    run = _store(request).get_run(project, run_id)
    if run is None:
        raise NotFoundException(detail=f"Run {run_id} not found in project {project}")
    return run


@put("/api/runs/{project:str}/{run_id:str}/color")
async def set_run_color(request: Request, project: str, run_id: str, data: dict) -> dict:
    color = data.get("color")  # hex string like "#ff0000", or None to clear
    _store(request).set_run_color(project, run_id, color)
    return {"ok": True}


@get("/api/runs/{project:str}/{run_id:str}/config")
async def get_config(request: Request, project: str, run_id: str) -> dict:
    return _store(request).get_config(project, run_id)


@get("/api/runs/{project:str}/{run_id:str}/metrics")
async def list_metric_keys(request: Request, project: str, run_id: str) -> list[str]:
    return _store(request).list_metric_keys(project, run_id)


@get("/api/runs/{project:str}/{run_id:str}/metrics/{key:path}")
async def get_metric(
    request: Request,
    project: str,
    run_id: str,
    key: str,
    max_points: int = 2000,
) -> dict:
    # {key:path} captures with leading slash — strip it
    key = key.lstrip("/")
    return _store(request).read_metric(project, run_id, key, max_points=max_points)


@get("/api/runs/{project:str}/{run_id:str}/media")
async def list_media(request: Request, project: str, run_id: str) -> list[str]:
    return _store(request).list_media(project, run_id)


@get("/api/runs/{project:str}/{run_id:str}/media/{filename:str}")
async def get_media_file(request: Request, project: str, run_id: str, filename: str) -> File:
    path = _store(request).get_media_path(project, run_id, filename)
    if path is None:
        raise NotFoundException(detail=f"Media file {filename} not found")
    return File(path=path)


@get("/api/projects/{project:str}/compare")
async def compare_runs(
    request: Request,
    project: str,
    run_ids: str,
    key: str,
    max_points: int = 2000,
) -> dict[str, dict]:
    store = _store(request)
    result = {}
    for rid in run_ids.split(","):
        rid = rid.strip()
        if rid:
            result[rid] = store.read_metric(project, rid, key, max_points=max_points)
    return result


# --- View state persistence ---

@get("/api/viewstate/{key:path}")
async def get_viewstate(request: Request, key: str) -> dict | list:
    key = key.lstrip("/")
    data = _store(request).read_viewstate(key)
    if data is None:
        raise NotFoundException(detail=f"No viewstate for key: {key}")
    return data


@put("/api/viewstate/{key:path}")
async def put_viewstate(request: Request, key: str, data: dict | list) -> dict:
    key = key.lstrip("/")
    _store(request).write_viewstate(key, data)
    return {"ok": True}


@delete("/api/viewstate/{key:path}", status_code=200)
async def delete_viewstate(request: Request, key: str) -> dict:
    key = key.lstrip("/")
    _store(request).delete_viewstate(key)
    return {"ok": True}
