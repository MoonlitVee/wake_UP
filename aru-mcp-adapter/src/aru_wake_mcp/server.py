"""Streamable HTTP MCP bridge between Aru and deamo-wake."""
from __future__ import annotations

import asyncio
import json
import os
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from deamo_wake import companion
from deamo_wake.engine import WakeEngine
from deamo_wake.storage import SQLiteStore
from mcp.server.fastmcp import FastMCP

DB_PATH = os.getenv("WAKE_DB_PATH", "./data/wake.sqlite3")
HOST = os.getenv("MCP_HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", os.getenv("MCP_PORT", "8000")))
VALID_DEVICES = {"iphone", "ipad", "macbook", "any"}
mcp = FastMCP("Aru Wake Scene Bridge", host=HOST, port=PORT)
_engine: WakeEngine | None = None
_init_lock = asyncio.Lock()


async def _disabled_runner(request, on_accepted, tools, interrupted):
    return {"accepted": False, "completed": False, "error": "Aru proactive owns wake execution"}


async def _get_engine() -> WakeEngine:
    global _engine
    if _engine is not None:
        return _engine
    async with _init_lock:
        if _engine is None:
            store = SQLiteStore(DB_PATH)
            engine = WakeEngine(store, runner=_disabled_runner)
            await engine.initialize()
            await engine.configure(enabled=False, wake_live=False)
            _engine = engine
    return _engine


async def _ensure_conversation(engine: WakeEngine, conversation_id: str) -> str:
    value = conversation_id.strip()
    if not value or len(value) > 200:
        raise ValueError("conversation_id must contain 1 to 200 characters")
    if await engine.store.get_conversation(value) is None:
        await engine.store.upsert_conversation(value)
    return value


def _put(target: dict[str, Any], key: str, value: Any) -> None:
    if value is not None and value != "":
        target[key] = value


def _decode_result(raw: Any) -> Any:
    if not isinstance(raw, str):
        return raw
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"raw": raw}


def _validate_device(device: str, *, allow_any: bool = False) -> str:
    value = device.strip().lower()
    allowed = VALID_DEVICES if allow_any else VALID_DEVICES - {"any"}
    if value not in allowed:
        raise ValueError("device must be iphone, ipad, macbook" + (", or any" if allow_any else ""))
    return value


def _device_condition(device: str, quiet_minutes: int, now: datetime) -> dict[str, Any]:
    device = _validate_device(device, allow_any=True)
    if type(quiet_minutes) is not int or not 5 <= quiet_minutes <= 720:
        raise ValueError("quiet_minutes must be an integer from 5 to 720")
    label = "设备" if device == "any" else {"iphone": "iPhone", "ipad": "iPad", "macbook": "Mac"}[device]
    return {
        "text": f"{label}静默至少 {quiet_minutes} 分钟后恢复活动",
        "rule": {
            "kind": "device_active", "place": None, "app": None,
            "device": device, "minutes": quiet_minutes, "between": None,
        },
        "summary": f"用户的{label}静默至少 {quiet_minutes} 分钟后重新开始使用",
        "set_at": now.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "met_at": None, "met_event": None,
    }


def _device_event(device: str, active: bool, at: str | None, event_id: str | None) -> dict[str, Any]:
    device = _validate_device(device)
    if type(active) is not bool:
        raise ValueError("active must be a boolean")
    stamp = at.strip() if isinstance(at, str) and at.strip() else datetime.now(timezone.utc).isoformat()
    try:
        parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("at must be an ISO timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError("at must include a timezone")
    stable_id = event_id.strip() if isinstance(event_id, str) and event_id.strip() else uuid4().hex
    if len(stable_id) > 160:
        raise ValueError("event_id must be at most 160 characters")
    return {
        "kind": "presence",
        "body": {
            "device": device, "source": "aru-wake-bridge",
            "at": parsed.astimezone(timezone.utc).isoformat(), "event_id": stable_id,
        },
        "semantic": {
            "active": active,
            "effective_state": "active" if active else "quiet",
        },
    }


async def _collar(conversation_id: str, action: str, **values: Any) -> dict[str, Any]:
    engine = await _get_engine()
    conversation_id = await _ensure_conversation(engine, conversation_id)
    arguments: dict[str, Any] = {"action": action}
    for key, value in values.items():
        _put(arguments, key, value)
    result = _decode_result(await engine.tool("collar_companion", arguments, conversation_id))
    return {"conversationId": conversation_id, "action": action, "result": result}


@mcp.tool()
async def wake_status(conversation_id: str) -> dict[str, Any]:
    """Read active scenes, alarms, notes, snooze state and next wake times."""
    return await _collar(conversation_id, "status")


@mcp.tool()
async def start_scene(
    conversation_id: str, scene_type: str, title: str | None = None,
    facts: list[str] | None = None, nudge: str | None = None,
    cadence_min: int | None = None, duration_min: int | None = None,
) -> dict[str, Any]:
    """Start a persistent scene and return its next wake time."""
    return await _collar(
        conversation_id, "start_scene", scene_type=scene_type, title=title,
        facts=facts, nudge=nudge, cadence_min=cadence_min, duration_min=duration_min,
    )


@mcp.tool()
async def update_scene(
    conversation_id: str, scene_id: str, title: str | None = None,
    facts: list[str] | None = None, nudge: str | None = None,
    cadence_min: int | None = None, duration_min: int | None = None,
) -> dict[str, Any]:
    """Update an existing scene and return its revised schedule."""
    return await _collar(
        conversation_id, "update_scene", scene_id=scene_id, title=title,
        facts=facts, nudge=nudge, cadence_min=cadence_min, duration_min=duration_min,
    )


@mcp.tool()
async def end_scene(
    conversation_id: str, scene_id: str, recreate_after_minutes: int | None = None
) -> dict[str, Any]:
    """End a scene. The host should cancel or ignore its pending proactive wake."""
    return await _collar(
        conversation_id, "end_scene", scene_id=scene_id,
        recreate_after_minutes=recreate_after_minutes,
    )


@mcp.tool()
async def set_repeat(
    conversation_id: str, title: str | None = None, note: str | None = None,
    minutes: int = 10, duration_min: int = 180,
) -> dict[str, Any]:
    """Create a bounded repeating scene with a 5 to 240 minute cadence."""
    return await _collar(
        conversation_id, "set_repeat", title=title, note=note,
        cadence_min=minutes, duration_min=duration_min,
    )


@mcp.tool()
async def set_alarm(conversation_id: str, at: str, note: str) -> dict[str, Any]:
    """Save a one-time alarm using a future ISO timestamp and short note."""
    return await _collar(conversation_id, "set_alarm", at=at, note=note)


@mcp.tool()
async def clear_alarm(conversation_id: str, alarm_id: str) -> dict[str, Any]:
    """Clear a stored alarm. Pass all to clear every pending alarm."""
    return await _collar(conversation_id, "clear_alarm", alarm_id=alarm_id)


@mcp.tool()
async def set_note(conversation_id: str, scene_id: str, note: str) -> dict[str, Any]:
    """Attach a short-lived note to an active scene."""
    return await _collar(conversation_id, "set_note", scene_id=scene_id, note=note)


@mcp.tool()
async def clear_note(conversation_id: str, scene_id: str) -> dict[str, Any]:
    """Clear a scene note."""
    return await _collar(conversation_id, "clear_note", scene_id=scene_id)


@mcp.tool()
async def snooze(conversation_id: str, minutes: int) -> dict[str, Any]:
    """Pause ordinary scene checks for 5 to 720 minutes."""
    return await _collar(conversation_id, "snooze", minutes=minutes)


@mcp.tool()
async def arm_device_active(
    conversation_id: str, quiet_minutes: int = 30, device: str = "any",
    title: str = "设备恢复活跃", nudge: str | None = None,
    duration_min: int = 720,
) -> dict[str, Any]:
    """Wait for a device to resume after a measured quiet period."""
    engine = await _get_engine()
    conversation_id = await _ensure_conversation(engine, conversation_id)
    now = engine.store.now()
    condition = _device_condition(device, quiet_minutes, now)
    snapshot = await engine._device_snapshot(now)
    scene = await companion.start_scene(
        engine.store, scene_type="custom", conversation_id=conversation_id,
        source="master_tool", facts=[condition["summary"]], nudge=nudge or "",
        cadence_min=240, duration_min=duration_min, immediate=False, title=title,
        wake_condition=condition, device_state=snapshot,
    )
    return {
        "conversationId": conversation_id, "armed": True,
        "condition": condition["summary"], "scene": companion._bj_view(scene),
        "collectorNote": "Send one quiet event, then a later active event after the requested interval.",
    }


@mcp.tool()
async def observe_device_activity(
    conversation_id: str, device: str, active: bool,
    at: str | None = None, event_id: str | None = None,
) -> dict[str, Any]:
    """Store a minimal device activity event; no screen, input, or content is accepted."""
    engine = await _get_engine()
    conversation_id = await _ensure_conversation(engine, conversation_id)
    event = _device_event(device, active, at, event_id)
    observed = await engine.observe(event)
    status = await companion.get_companion_status(engine.store)
    matched = []
    for scene in status.get("active_scenes") or []:
        condition = scene.get("wake_condition")
        if isinstance(condition, dict) and condition.get("met_at"):
            matched.append({
                "scene_id": scene.get("id"), "title": scene.get("title"),
                "met_at": condition.get("met_at"),
                "event": condition.get("met_event"),
            })
    return {
        "conversationId": conversation_id, "stored": observed,
        "event": {
            "device": event["body"]["device"], "active": active,
            "at": event["body"]["at"], "event_id": event["body"]["event_id"],
        },
        "matchedScenes": matched, "shouldWake": bool(matched),
    }


def main() -> None:
    import hmac
    import uvicorn
    from starlette.responses import PlainTextResponse

    transport = os.getenv("MCP_TRANSPORT", "streamable-http")
    if transport == "stdio":
        mcp.run(transport="stdio")
        return
    if transport != "streamable-http":
        raise RuntimeError("Only streamable-http and stdio are supported")
    expected = os.environ["MCP_TOKEN"].strip().encode("ascii")
    if len(expected) < 32 or not expected.isalnum():
        raise RuntimeError("Set MCP_TOKEN to at least 32 random alphanumeric characters")
    app = mcp.streamable_http_app()

    async def protected(scope, receive, send):
        if scope["type"] == "http":
            values = [v for k, v in scope["headers"] if k.lower() == b"authorization"]
            header = values[0] if len(values) == 1 else b""
            scheme, _, token = header.partition(b" ")
            if scheme.lower() != b"bearer" or not hmac.compare_digest(token, expected):
                response = PlainTextResponse(
                    "Unauthorized", status_code=401,
                    headers={"WWW-Authenticate": "Bearer", "Cache-Control": "no-store"},
                )
                return await response(scope, receive, send)
        await app(scope, receive, send)

    uvicorn.run(protected, host=HOST, port=PORT, access_log=False)


if __name__ == "__main__":
    main()
