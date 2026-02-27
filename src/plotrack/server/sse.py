from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator

from litestar import get, Request
from litestar.response import Stream

from plotrack.server.reader import DataStore


@get("/api/sse/{project:str}/{run_id:str}", media_type="text/event-stream")
async def sse_run(request: Request, project: str, run_id: str) -> Stream:
    """SSE endpoint that pushes new metric data as it arrives.

    Polls binary file sizes every 150ms and streams only new bytes to the client.
    """
    store: DataStore = request.app.state["store"]

    async def generate() -> AsyncGenerator[str, None]:
        offsets: dict[str, int] = {}
        known_keys: set[str] = set()

        while True:
            await asyncio.sleep(0.15)

            current_keys = set(store.list_metric_keys(project, run_id))
            new_keys = current_keys - known_keys
            if new_keys:
                known_keys.update(new_keys)
                yield f"event: new_keys\ndata: {json.dumps(sorted(current_keys))}\n\n"

            updates: dict[str, list[dict]] = {}
            for key in known_keys:
                offset = offsets.get(key, 0)
                points, new_offset = store.read_metric_since(
                    project, run_id, key, offset
                )
                if points:
                    updates[key] = points
                    offsets[key] = new_offset

            if updates:
                yield f"event: metrics\ndata: {json.dumps(updates)}\n\n"

            meta = store.get_run(project, run_id)
            if meta and meta.get("finished"):
                final_updates: dict[str, list[dict]] = {}
                for key in known_keys:
                    offset = offsets.get(key, 0)
                    points, new_offset = store.read_metric_since(
                        project, run_id, key, offset
                    )
                    if points:
                        final_updates[key] = points
                if final_updates:
                    yield f"event: metrics\ndata: {json.dumps(final_updates)}\n\n"
                yield f"event: finished\ndata: {{}}\n\n"
                return

    return Stream(generate(), media_type="text/event-stream")
