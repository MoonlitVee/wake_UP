"""Authenticated ASGI entrypoint for MCP and iPhone activity events."""
from __future__ import annotations

import hmac
import json
import os
from typing import Any

import uvicorn
from deamo_wake import companion
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse

from .server import (
    HOST,
    PORT,
    _device_event,
    _ensure_conversation,
    _get_engine,
    mcp,
)

MAX_BODY_BYTES = 4096
IPHONE_EVENT_PATH = "/events/iphone"
_ALLOWED_FIELDS = {"conversation_id", "state", "at", "event_id"}


def parse_iphone_payload(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("JSON body must be an object")
    unknown = set(payload) - _ALLOWED_FIELDS
    if unknown:
        raise ValueError("unsupported fields: " + ", ".join(sorted(unknown)))
    conversation_id = str(payload.get("conversation_id") or "").strip()
    if not conversation_id or len(conversation_id) > 200:
        raise ValueError("conversation_id must contain 1 to 200 characters")
    state = str(payload.get("state") or "").strip().lower()
    if state not in {"active", "quiet"}:
        raise ValueError("state must be active or quiet")
    at = payload.get("at")
    event_id = payload.get("event_id")
    if at is not None and not isinstance(at, str):
        raise ValueError("at must be an ISO timestamp string")
    if event_id is not None and not isinstance(event_id, str):
        raise ValueError("event_id must be a string")
    return {
        "conversation_id": conversation_id,
        "active": state == "active",
        "at": at,
        "event_id": event_id,
    }


async def apply_iphone_payload(payload: dict[str, Any]) -> dict[str, Any]:
    parsed = parse_iphone_payload(payload)
    engine = await _get_engine()
    conversation_id = await _ensure_conversation(engine, parsed["conversation_id"])
    event = _device_event(
        "iphone", parsed["active"], parsed["at"], parsed["event_id"]
    )
    observed = await engine.observe(event)
    status = await companion.get_companion_status(engine.store)
    matched = []
    for scene in status.get("active_scenes") or []:
        condition = scene.get("wake_condition")
        if isinstance(condition, dict) and condition.get("met_at"):
            matched.append({
                "scene_id": scene.get("id"),
                "title": scene.get("title"),
                "met_at": condition.get("met_at"),
                "event": condition.get("met_event"),
            })
    return {
        "ok": True,
        "conversationId": conversation_id,
        "stored": observed,
        "event": {
            "device": "iphone",
            "state": "active" if parsed["active"] else "quiet",
            "at": event["body"]["at"],
            "event_id": event["body"]["event_id"],
        },
        "matchedScenes": matched,
        "shouldWake": bool(matched),
    }


def _authorized(scope: dict[str, Any], expected: bytes) -> bool:
    values = [v for k, v in scope.get("headers", []) if k.lower() == b"authorization"]
    header = values[0] if len(values) == 1 else b""
    scheme, _, token = header.partition(b" ")
    return scheme.lower() == b"bearer" and hmac.compare_digest(token, expected)


def create_app(expected: bytes):
    mcp_app = mcp.streamable_http_app()

    async def app(scope, receive, send):
        if scope["type"] != "http":
            return await mcp_app(scope, receive, send)
        if not _authorized(scope, expected):
            response = PlainTextResponse(
                "Unauthorized",
                status_code=401,
                headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
            )
            return await response(scope, receive, send)
        if scope.get("path") != IPHONE_EVENT_PATH:
            return await mcp_app(scope, receive, send)
        if scope.get("method") != "POST":
            response = JSONResponse({"error": "method_not_allowed"}, status_code=405)
            return await response(scope, receive, send)
        request = Request(scope, receive)
        content_length = request.headers.get("content-length")
        if content_length and int(content_length) > MAX_BODY_BYTES:
            response = JSONResponse({"error": "body_too_large"}, status_code=413)
            return await response(scope, receive, send)
        body = await request.body()
        if len(body) > MAX_BODY_BYTES:
            response = JSONResponse({"error": "body_too_large"}, status_code=413)
            return await response(scope, receive, send)
        try:
            payload = json.loads(body)
            result = await apply_iphone_payload(payload)
        except (json.JSONDecodeError, ValueError) as exc:
            response = JSONResponse({"error": "invalid_request", "detail": str(exc)}, status_code=400)
            return await response(scope, receive, send)
        response = JSONResponse(result, headers={"Cache-Control": "no-store"})
        return await response(scope, receive, send)

    return app


def main() -> None:
    transport = os.getenv("MCP_TRANSPORT", "streamable-http")
    if transport == "stdio":
        mcp.run(transport="stdio")
        return
    if transport != "streamable-http":
        raise RuntimeError("Only streamable-http and stdio are supported")
    expected = os.environ["MCP_TOKEN"].strip().encode("ascii")
    if len(expected) < 32 or not expected.isalnum():
        raise RuntimeError("Set MCP_TOKEN to at least 32 random alphanumeric characters")
    uvicorn.run(create_app(expected), host=HOST, port=PORT, access_log=False)


if __name__ == "__main__":
    main()
