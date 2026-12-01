
"""Map routes (Dhavni — US-14).

* ``GET /projects/{p}/graph`` (``view``) — the snapshot. ``?revision=r`` answers **304** when *r*
  is still current, so a client re-checking after a reconnect downloads nothing. The serialised
  snapshot is built once per revision and shared by every viewer (``snapshot_cache``).
* ``PUT /projects/{p}/graph/positions`` (``req.comment``) — save where nodes are. The layout is
  shared, so arranging it is for members who take part in the discussion, not viewers. Publishes
  a layout-only ``graph.delta`` (no sentences) so other open maps move the same nodes.
"""

import gzip
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response

from app.api.deps import DbSession, requires
from app.graph import deltas, positions
from app.graph import service as graph_service
from app.graph.schemas import GraphSnapshot, PositionsUpdate
from app.graph.snapshot_cache import SnapshotCache, cache_key, get_snapshot_cache
from app.models import Project
from app.schemas.common import ErrorResponse
from app.services.access import AccessContext

router = APIRouter(tags=["map"])


def accepts_gzip(accept_encoding: str) -> bool:
    """Return whether gzip is acceptable under the Accept-Encoding header.

    An explicit gzip quality value takes precedence over the wildcard.
    A quality value of zero means that the encoding is not acceptable.
    """

    qualities: dict[str, float] = {}

    for part in accept_encoding.lower().split(","):
        coding, *params = part.strip().split(";")
        coding = coding.strip()

        if not coding:
            continue

        quality = 1.0

        for param in params:
            key, separator, value = param.strip().partition("=")

            if separator and key.strip() == "q":
                try:
                    quality = float(value.strip())
                except ValueError:
                    quality = 0.0
                break

        # Quality values must be between 0 and 1.
        # This also rejects NaN and infinity.
        if not 0.0 <= quality <= 1.0:
            quality = 0.0

        qualities[coding] = quality

    # An explicit gzip entry takes precedence over the wildcard,
    # even when the wildcard appears first in the header.
    if "gzip" in qualities:
        return qualities["gzip"] > 0.0

    return qualities.get("*", 0.0) > 0.0


@router.get(
    "/projects/{project_id}/graph",
    response_model=GraphSnapshot,
    summary="The requirements map: requirements as nodes, findings as edges",
    responses={
        304: {"description": "`revision` is still the current revision"},
        404: {"model": ErrorResponse},
    },
)
def get_graph(
    project_id: uuid.UUID,
    ctx: Annotated[AccessContext, requires("view")],
    db: DbSession,
    cache: Annotated[SnapshotCache, Depends(get_snapshot_cache)],
    include_dismissed: Annotated[bool, Query()] = False,
    revision: Annotated[
        int | None, Query(ge=0, description="The revision the client holds")
    ] = None,
    accept_encoding: Annotated[str, Header()] = "",
) -> GraphSnapshot | Response:
    project = db.get(Project, project_id)
    current = project.graph_revision if project is not None else 0

    # The client already has the current graph revision.
    if revision is not None and project is not None and current == revision:
        return Response(
            status_code=304,
            headers={"Vary": "Accept-Encoding"},
        )

    def build() -> bytes:
        # Already a validated GraphSnapshot: serialise it once instead of letting the response
        # model validate thousands of edges a second time. ``snapshot`` reads the revision from
        # the same (already loaded) project row, so its label matches the cache key.
        snapshot = graph_service.snapshot(
            db,
            project_id,
            include_dismissed=include_dismissed,
        )
        return snapshot.model_dump_json().encode()

    key = cache_key(
        project_id,
        current,
        include_dismissed=include_dismissed,
    )

    # The cache stores gzip-compressed JSON bytes.
    body = cache.get_or_build(key, build)

    if accepts_gzip(accept_encoding):
        return Response(
            content=body,
            media_type="application/json",
            headers={
                "Content-Encoding": "gzip",
                "Vary": "Accept-Encoding",
            },
        )

    # Return ordinary JSON when the client does not accept gzip.
    return Response(
        content=gzip.decompress(body),
        media_type="application/json",
        headers={"Vary": "Accept-Encoding"},
    )


@router.put(
    "/projects/{project_id}/graph/positions",
    status_code=204,
    summary="Save node positions (the shared layout)",
    responses={
        400: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
    },
)
def put_positions(
    project_id: uuid.UUID,
    body: PositionsUpdate,
    ctx: Annotated[AccessContext, requires("req.comment")],
    db: DbSession,
) -> Response:
    saved = positions.save(db, project_id, body.positions, ctx.user.id)

    deltas.publish(
        db,
        project_id,
        deltas.Change(requirements=set(saved)),
        actor=ctx.user,
    )

    return Response(status_code=204)
