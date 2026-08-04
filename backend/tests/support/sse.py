import json
from typing import Any


def parse_sse_events(raw: str) -> list[tuple[str, dict[str, Any]]]:
    """Parses a raw SSE response body (`event: <name>\\ndata: <json>\\n\\n`
    blocks, per app/api/v1/chat.py's `_sse_event()`) into `(event_name,
    decoded_data)` pairs, in stream order. Returns `dict[str, Any]` (rather
    than a stricter type) for the same reason `httpx.Response.json()`
    does — callers assert against ad hoc shapes per event type."""
    events: list[tuple[str, dict[str, Any]]] = []
    for block in raw.strip().split("\n\n"):
        if not block.strip():
            continue
        event_name = "message"
        data_lines: list[str] = []
        for line in block.splitlines():
            if line.startswith("event:"):
                event_name = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_lines.append(line[len("data:") :].strip())
        events.append((event_name, json.loads("\n".join(data_lines))))
    return events


def reconstruct_chat_response(raw: str) -> dict[str, Any]:
    """Reassembles the pre-Sprint-10 `{"answer", "citations", "session_id"}`
    POST /api/v1/chat response shape from its SSE body, so tests written
    against that JSON contract keep asserting the same shape now that the
    route streams (roadmap Sprint 10 Task 1)."""
    events = parse_sse_events(raw)
    answer = "".join(str(data["token"]) for name, data in events if name == "token")
    [citations_data] = [data for name, data in events if name == "citations"]
    return {
        "answer": answer,
        "citations": citations_data["citations"],
        "session_id": citations_data["session_id"],
    }
