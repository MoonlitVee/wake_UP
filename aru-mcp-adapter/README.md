# Aru Wake MCP Bridge

Required Notice: Copyright 2026 KKarsyline

This is a personal, noncommercial MCP bridge for `wake_UP`. It keeps persistent scenes, notes, alarms and schedule metadata in SQLite while Aru provides the actual proactive wake and message delivery.

## Why the bridge is split this way

The upstream project expects a host chat runtime, model runner, notifier and optional device event sources. Aru already has a native proactive wake mechanism, so this bridge deliberately disables the upstream background runner. It exposes scene state as MCP tools and lets Aru schedule the returned times through its own proactive capability.

The first version does not collect location, app usage, presence or health data. Those inputs require separate user authorization and event collectors.

## MCP tools

- `wake_status`
- `start_scene`
- `update_scene`
- `end_scene`
- `set_repeat`
- `set_alarm`
- `clear_alarm`
- `set_note`
- `clear_note`
- `snooze`

Use one stable collaborator-level conversation ID when scenes should continue across chat threads. Do not store full chat transcripts in facts or notes; keep only the minimum context needed for a later wake.

## Host workflow

1. When a real ongoing situation begins, call `start_scene`.
2. Read the returned scene and next time.
3. Create an Aru proactive wake whose goal says to read `wake_status`, handle the due scene and schedule the next wake if needed.
4. If the situation changes, call `update_scene` and update the host wake.
5. When it ends, call `end_scene` and cancel or ignore the corresponding host wake.
6. Notes are short-lived reminders for later wakes, not long-term memory.

## Railway deployment

Create a separate Railway service from the `aru-mcp-adapter` branch of `MoonlitVee/wake_UP`. Keep the repository root as the build root; `railway.toml` selects the nested Dockerfile.

Attach a persistent volume at `/data` and set:

```text
WAKE_DB_PATH=/data/wake.sqlite3
MCP_HOST=0.0.0.0
MCP_TRANSPORT=streamable-http
```

Railway supplies `PORT`. Generate a public HTTPS domain and connect `https://YOUR_DOMAIN/mcp` in Aru as a Streamable HTTP MCP service. Protect the endpoint with an authenticated gateway or private network before storing sensitive scene facts.

## Local run

From the repository root:

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e .
pip install -e ./aru-mcp-adapter
WAKE_DB_PATH=./wake.sqlite3 aru-wake-mcp
```

## License

The upstream project and this modified adapter are limited to purposes permitted by the PolyForm Noncommercial License 1.0.0 in the repository root. Preserve the required notice and license terms when copying or sharing the code.
