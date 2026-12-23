import asyncio
import json

from aru_wake_mcp import server


class FakeStore:
    def __init__(self):
        self.conversations = set()

    async def get_conversation(self, conversation_id):
        return {"id": conversation_id} if conversation_id in self.conversations else None

    async def upsert_conversation(self, conversation_id):
        self.conversations.add(conversation_id)


class FakeEngine:
    def __init__(self):
        self.store = FakeStore()
        self.calls = []

    async def tool(self, name, arguments, conversation_id):
        self.calls.append((name, arguments, conversation_id))
        return json.dumps({"ok": True, "arguments": arguments})


def run(coro):
    return asyncio.run(coro)


def use_engine(monkeypatch):
    engine = FakeEngine()

    async def fake_get_engine():
        return engine

    monkeypatch.setattr(server, "_get_engine", fake_get_engine)
    return engine


def test_repeat_maps_minutes_to_upstream_cadence(monkeypatch):
    engine = use_engine(monkeypatch)
    result = run(server.set_repeat("conversation-1", minutes=20, duration_min=90))
    assert result["result"]["ok"] is True
    _, arguments, conversation_id = engine.calls[-1]
    assert conversation_id == "conversation-1"
    assert arguments["cadence_min"] == 20
    assert "minutes" not in arguments


def test_alarm_maps_only_supported_fields(monkeypatch):
    engine = use_engine(monkeypatch)
    run(server.set_alarm("conversation-1", "2030-01-01T09:00:00+08:00", "回来看看"))
    _, arguments, _ = engine.calls[-1]
    assert arguments == {
        "action": "set_alarm",
        "at": "2030-01-01T09:00:00+08:00",
        "note": "回来看看",
    }


def test_collar_decodes_upstream_json(monkeypatch):
    use_engine(monkeypatch)
    result = run(server.wake_status("conversation-2"))
    assert isinstance(result["result"], dict)
    assert result["result"]["ok"] is True


def test_empty_conversation_id_is_rejected(monkeypatch):
    use_engine(monkeypatch)
    try:
        run(server.wake_status("   "))
    except ValueError as exc:
        assert "conversation_id" in str(exc)
    else:
        raise AssertionError("expected ValueError")
