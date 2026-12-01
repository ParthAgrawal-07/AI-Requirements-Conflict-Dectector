"""Body-size guard edges (Role 5 — NFR-35): messages other than body chunks pass through
uncounted."""

import asyncio

import pytest
from starlette.types import Message, Receive, Scope, Send

from app.core.middleware import BodyLimit, MaxBodySizeMiddleware

pytestmark = pytest.mark.unit


def test_a_disconnect_message_is_passed_on_and_not_counted() -> None:
    seen: list[Message] = []

    async def inner(_scope: Scope, receive: Receive, _send: Send) -> None:
        seen.append(await receive())
        seen.append(await receive())

    messages: list[Message] = [
        {"type": "http.disconnect"},
        {"type": "http.request", "body": b"12345", "more_body": False},
    ]

    async def receive() -> Message:
        return messages.pop(0)

    async def send(_message: Message) -> None:
        raise AssertionError("the guard sends nothing itself")

    guard = MaxBodySizeMiddleware(inner, limits={("POST", "/upload"): BodyLimit(5, "Too big")})
    scope: Scope = {"type": "http", "method": "POST", "path": "/upload", "headers": []}

    asyncio.run(guard(scope, receive, send))

    assert [m["type"] for m in seen] == ["http.disconnect", "http.request"]
