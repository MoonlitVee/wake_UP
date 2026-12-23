from datetime import datetime, timezone

import pytest

from aru_wake_mcp.server import _device_condition, _device_event


def test_device_condition_is_structured_without_slm():
    condition = _device_condition("iphone", 30, datetime(2030, 1, 1, tzinfo=timezone.utc))
    assert condition["rule"] == {
        "kind": "device_active", "place": None, "app": None,
        "device": "iphone", "minutes": 30, "between": None,
    }
    assert condition["met_at"] is None


def test_device_event_contains_only_minimal_presence_fields():
    event = _device_event("iphone", True, "2030-01-01T08:00:00+08:00", "event-1")
    assert event["kind"] == "presence"
    assert event["body"]["device"] == "iphone"
    assert event["body"]["event_id"] == "event-1"
    assert event["semantic"] == {"active": True, "effective_state": "active"}
    assert set(event["body"]) == {"device", "source", "at", "event_id"}


def test_device_event_rejects_any_and_naive_time():
    with pytest.raises(ValueError):
        _device_event("any", True, None, None)
    with pytest.raises(ValueError):
        _device_event("iphone", False, "2030-01-01T08:00:00", "event-2")


def test_quiet_minutes_are_bounded():
    with pytest.raises(ValueError):
        _device_condition("any", 4, datetime.now(timezone.utc))
    with pytest.raises(ValueError):
        _device_condition("any", 721, datetime.now(timezone.utc))
