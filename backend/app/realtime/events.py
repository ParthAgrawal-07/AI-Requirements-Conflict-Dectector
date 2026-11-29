"""Real-time event envelope (Dhavni — US-03, US-29, design update §3.4).

Every message pushed to browsers has the same shape::

    {"type": "analysis.progress", "workspace_id": "...", "project_id": "...",
     "channel_id": null, "entity_id": "<document id>", "at": "2026-10-24T10:42:00Z",
     "data": {...}}

* ``type`` is ``<area>.<what happened>``; the constants below are the ones that exist today.
* ``workspace_id`` decides who may receive it (the gateway checks membership on subscribe);
  ``project_id`` / ``channel_id`` narrow it further.
* ``data`` carries ids, states and numbers only — never requirement or message text (CR-04).
  A client that needs the text re-reads it over REST, which also re-checks permissions.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.graph.schemas import GraphDelta

ANALYSIS_PROGRESS = "analysis.progress"  # a document moved to a new stage or percentage (US-03)
ANALYSIS_COMPLETED = "analysis.completed"  # an analysis run finished or is waiting for budget
MEMBERSHIP_REVOKED = "membership.revoked"  # the gateway closes the member's sockets (US-26, S2)
GRAPH_DELTA = "graph.delta"  # nodes/edges changed on the live map (US-14, S3)
# Issues (US-52, S4): opened, edited, closed, reopened, commented.
ISSUE_OPENED = "issue.opened"
ISSUE_UPDATED = "issue.updated"
ISSUE_CLOSED = "issue.closed"
ISSUE_REOPENED = "issue.reopened"
ISSUE_COMMENTED = "issue.commented"
# Change requests (US-33, US-35, S4): opened, then edited, reviewed, merged, closed or withdrawn.
CHANGE_REQUEST_OPENED = "change_request.opened"
CHANGE_REQUEST_UPDATED = "change_request.updated"
CHANGE_REQUEST_CHECKED = "change_request.checked"  # a consequence report is ready (US-34)
# Channels (US-28, Madhav). ``data.private`` is true for a private channel: the gateway then
# forwards the event only to sockets subscribed to that channel by id (re-checked membership).
CHANNEL_CREATED = "channel.created"
CHANNEL_UPDATED = "channel.updated"  # renamed, topic changed or archived
CHANNEL_MEMBER_REMOVED = "channel.member_removed"  # the gateway drops that user's subscription
# Messages (US-29, Dhavni). Ids only; the client re-reads the message over REST.
MESSAGE_CREATED = "message.created"
MESSAGE_UPDATED = "message.updated"
MESSAGE_DELETED = "message.deleted"
# Change requests: review and merge (US-35, Parth). Ids only.
CHANGE_REQUEST_REVIEWED = "change_request.reviewed"
CHANGE_REQUEST_MERGED = "change_request.merged"
CHANGE_REQUEST_CLOSED = "change_request.closed"  # closed without merge, or withdrawn
# Notifications (US-38, Madhav): ``data.recipient_id`` — the gateway sends it to that person only.
NOTIFICATION_CREATED = "notification.created"
# AI suggestions (US-45, Madhav): a finding's options are ready (or failed); read over REST.
SUGGESTION_READY = "suggestion.ready"
# Discussion, votes and links on a requirement (US-53, Madhav): the drawer re-reads them.
REQUIREMENT_ACTIVITY = "requirement.activity"
# The updated SRS (US-61, Bansil): a section was written, the draft is ready, a version published.
SRS_SECTION_READY = "srs.section_ready"
SRS_DRAFT_READY = "srs.draft_ready"
SRS_PUBLISHED = "srs.published"

EVENT_TYPES = frozenset(
    {
        ANALYSIS_PROGRESS,
        ANALYSIS_COMPLETED,
        MEMBERSHIP_REVOKED,
        GRAPH_DELTA,
        ISSUE_OPENED,
        ISSUE_UPDATED,
        ISSUE_CLOSED,
        ISSUE_REOPENED,
        ISSUE_COMMENTED,
        CHANGE_REQUEST_OPENED,
        CHANGE_REQUEST_UPDATED,
        CHANGE_REQUEST_CHECKED,
        CHANNEL_CREATED,
        CHANNEL_UPDATED,
        CHANNEL_MEMBER_REMOVED,
        MESSAGE_CREATED,
        MESSAGE_UPDATED,
        MESSAGE_DELETED,
        CHANGE_REQUEST_REVIEWED,
        CHANGE_REQUEST_MERGED,
        CHANGE_REQUEST_CLOSED,
        NOTIFICATION_CREATED,
        SUGGESTION_READY,
        REQUIREMENT_ACTIVITY,
        SRS_SECTION_READY,
        SRS_DRAFT_READY,
        SRS_PUBLISHED,
    }
)


class Event(BaseModel):
    type: str
    workspace_id: uuid.UUID
    project_id: uuid.UUID | None = None
    channel_id: uuid.UUID | None = None
    entity_id: uuid.UUID | None = None
    at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    data: dict[str, Any] = Field(default_factory=dict)


def analysis_progress(
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    document_id: uuid.UUID,
    status: str,
    progress_percent: int,
    stage: str | None = None,
    error_message: str | None = None,
) -> Event:
    """A document's processing state, as ``GET /documents/{id}`` would report it."""
    return Event(
        type=ANALYSIS_PROGRESS,
        workspace_id=workspace_id,
        project_id=project_id,
        entity_id=document_id,
        data={
            "document_id": str(document_id),
            "status": status,
            "progress_percent": progress_percent,
            "stage": stage,
            "error_message": error_message,
        },
    )


def channel_event(
    event_type: str,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    channel_id: uuid.UUID,
    private: bool,
    **data: Any,
) -> Event:
    """A channel changed (``channel.*``). ``data`` holds ids and flags only — never names."""
    return Event(
        type=event_type,
        workspace_id=workspace_id,
        project_id=project_id,
        channel_id=channel_id,
        entity_id=channel_id,
        data={"channel_id": str(channel_id), "private": private, **data},
    )


def membership_revoked(*, workspace_id: uuid.UUID, user_id: uuid.UUID) -> Event:
    """The user left or was removed: the gateway closes their sockets (US-26, NFR-27)."""
    return Event(
        type=MEMBERSHIP_REVOKED,
        workspace_id=workspace_id,
        entity_id=user_id,
        data={"user_id": str(user_id)},
    )


def message_event(
    event_type: str,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    channel_id: uuid.UUID,
    private: bool,
    message_id: uuid.UUID,
    parent_id: uuid.UUID | None,
    author_id: uuid.UUID | None,
    mentions: list[str],
) -> Event:
    """A message was posted, edited or deleted (``message.*``). Never the body (CR-04)."""
    return Event(
        type=event_type,
        workspace_id=workspace_id,
        project_id=project_id,
        channel_id=channel_id,
        entity_id=message_id,
        data={
            "message_id": str(message_id),
            "channel_id": str(channel_id),
            "parent_id": str(parent_id) if parent_id else None,
            "author_id": str(author_id) if author_id else None,  # None: a system card
            "mentions": mentions,
            "private": private,
        },
    )


def change_request_event(
    event_type: str,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    change_request_id: uuid.UUID,
    requirement_id: uuid.UUID,
    number: int,
    status: str,
    proposal_revision: int,
    actor_id: uuid.UUID | None,
    **data: Any,
) -> Event:
    """A change request changed (``change_request.*``). Ids, number, state — never its text."""
    return Event(
        type=event_type,
        workspace_id=workspace_id,
        project_id=project_id,
        entity_id=change_request_id,
        data={
            "change_request_id": str(change_request_id),
            "requirement_id": str(requirement_id),
            "number": number,
            "status": status,
            "proposal_revision": proposal_revision,
            "actor_id": str(actor_id) if actor_id else None,
            **data,
        },
    )


def graph_delta(*, workspace_id: uuid.UUID, delta: GraphDelta) -> Event:
    """The live map changed (US-14). ``data`` is the :class:`~app.graph.schemas.GraphDelta`:
    ids, states, labels and sentences naming requirements by ID — never requirement text."""
    return Event(
        type=GRAPH_DELTA,
        workspace_id=workspace_id,
        project_id=delta.project_id,
        data=delta.model_dump(mode="json"),
    )


def issue_event(
    event_type: str,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    issue_id: uuid.UUID,
    number: int,
    status: str,
    actor_id: uuid.UUID | None,
    assignee_ids: list[uuid.UUID],
    **data: Any,
) -> Event:
    """An issue changed (``issue.*``). Ids, its number and state — never its title or body."""
    return Event(
        type=event_type,
        workspace_id=workspace_id,
        project_id=project_id,
        entity_id=issue_id,
        data={
            "issue_id": str(issue_id),
            "number": number,
            "status": status,
            "actor_id": str(actor_id) if actor_id else None,
            "assignee_ids": [str(a) for a in assignee_ids],
            **data,
        },
    )


def analysis_completed(
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    run_id: uuid.UUID,
    subject_id: uuid.UUID,
    status: str,
    scope: str = "document",
    pairs_total: int,
    pairs_failed: int,
    checks_total: int,
    checks_failed: int,
) -> Event:
    """An analysis run ended (or is parked for budget). Counts only; findings are read over REST."""
    return Event(
        type=ANALYSIS_COMPLETED,
        workspace_id=workspace_id,
        project_id=project_id,
        entity_id=run_id,
        data={
            "run_id": str(run_id),
            "subject_id": str(subject_id),
            "scope": scope,  # document, requirement (a post, US-31) or change_request
            "status": status,
            "pairs_total": pairs_total,
            "pairs_failed": pairs_failed,
            "checks_total": checks_total,
            "checks_failed": checks_failed,
        },
    )


def notification_created(
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID | None,
    notification_id: uuid.UUID,
    recipient_id: uuid.UUID,
    kind: str,
    group: str,
) -> Event:
    """Someone has a new (or refreshed) notification. Ids and its kind only; read it over REST."""
    return Event(
        type=NOTIFICATION_CREATED,
        workspace_id=workspace_id,
        project_id=project_id,
        entity_id=notification_id,
        data={
            "notification_id": str(notification_id),
            "recipient_id": str(recipient_id),
            "kind": kind,
            "group": group,
        },
    )


def suggestion_ready(
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    suggestion_id: uuid.UUID,
    finding_id: uuid.UUID,
    status: str,
) -> Event:
    """A finding's suggestions are ready or failed (US-45). The options are read over REST."""
    return Event(
        type=SUGGESTION_READY,
        workspace_id=workspace_id,
        project_id=project_id,
        entity_id=suggestion_id,
        data={"suggestion_id": str(suggestion_id), "finding_id": str(finding_id), "status": status},
    )


def requirement_activity(
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    requirement_id: uuid.UUID,
    what: str,
    actor_id: uuid.UUID,
) -> Event:
    """Someone commented on, voted on or linked a requirement (``what``: comment, vote, link).
    Ids only — the comment itself is read over REST (CR-04)."""
    return Event(
        type=REQUIREMENT_ACTIVITY,
        workspace_id=workspace_id,
        project_id=project_id,
        entity_id=requirement_id,
        data={"requirement_id": str(requirement_id), "what": what, "actor_id": str(actor_id)},
    )


def srs_event(
    event_type: str,
    *,
    workspace_id: uuid.UUID,
    project_id: uuid.UUID,
    srs_id: uuid.UUID,
    **data: Any,
) -> Event:
    """An updated SRS changed (``srs.*``). Ids, section keys and labels — never its text."""
    return Event(
        type=event_type,
        workspace_id=workspace_id,
        project_id=project_id,
        entity_id=srs_id,
        data={"srs_id": str(srs_id), **data},
    )
