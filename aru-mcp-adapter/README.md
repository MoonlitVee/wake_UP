# Aru Wake MCP Bridge

Required Notice: Copyright 2026 KKarsyline

This is a personal, noncommercial MCP bridge for `wake_UP`. It keeps persistent scenes, notes, alarms and schedule metadata in SQLite while Aru provides the actual proactive wake and message delivery.

## MCP tools

The bridge exposes scene, alarm, note and snooze tools plus two minimal device-presence tools:

- `arm_device_active` creates a structured wait condition without an extra classifier model.
- `observe_device_activity` accepts only device type, active/quiet state, timestamp and stable event ID. It does not accept screen content, keystrokes, message text or app content.

A quiet event must establish the start of the quiet interval. A later active event can match the armed condition after the configured number of minutes. The result returns `shouldWake` and matched scene IDs; the Aru host then creates or fires a proactive wake.

Supported devices are `iphone`, `ipad` and `macbook`; an armed condition may target one device or `any`. Quiet duration is 5–720 minutes. Location, App usage and health events remain disabled in this phase.

## Deployment

Deploy the `aru-mcp-adapter` branch as a separate Railway service. Keep repository root as build root; `railway.toml` selects the nested Dockerfile. Attach a persistent volume at `/data` and set:

```text
WAKE_DB_PATH=/data/wake.sqlite3
MCP_HOST=0.0.0.0
MCP_TRANSPORT=streamable-http
MCP_TOKEN=<at least 32 random alphanumeric characters>
```

Railway supplies `PORT`. Connect `https://YOUR_DOMAIN/mcp` to Aru with the custom header `Authorization: Bearer <MCP_TOKEN>`.

## Privacy and host responsibilities

Use one stable collaborator-level conversation ID when scenes should continue across chat threads. Store only minimal facts and notes. Aru remains responsible for proactive scheduling and delivery. An external device collector still needs to submit quiet/active events; this repository does not grant itself device access.

## License

The upstream project and this modified adapter are limited to purposes permitted by the PolyForm Noncommercial License 1.0.0 in the repository root. Preserve the required notice and license terms when copying or sharing the code.
