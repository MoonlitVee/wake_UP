import pytest

from aru_wake_mcp.webhook import parse_iphone_payload


def test_parse_quiet_payload():
    parsed = parse_iphone_payload({
        "conversation_id": "collaborator-1",
        "state": "quiet",
        "at": "2030-01-01T08:00:00+08:00",
        "event_id": "ios-quiet-1",
    })
    assert parsed == {
        "conversation_id": "collaborator-1",
        "active": False,
        "at": "2030-01-01T08:00:00+08:00",
        "event_id": "ios-quiet-1",
    }


def test_parse_active_payload():
    parsed = parse_iphone_payload({"conversation_id": "c", "state": "ACTIVE"})
    assert parsed["active"] is True


def test_rejects_content_and_unknown_fields():
    with pytest.raises(ValueError, match="unsupported fields"):
        parse_iphone_payload({
            "conversation_id": "c", "state": "active",
            "screen_content": "must not be accepted",
        })


def test_rejects_invalid_state():
    with pytest.raises(ValueError, match="active or quiet"):
        parse_iphone_payload({"conversation_id": "c", "state": "unknown"})
