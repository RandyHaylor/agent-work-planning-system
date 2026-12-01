"""Reads a saved `claude -p --output-format json` reply: final text, cost, input tokens; parses the JSON answer."""
import json, re


def final(saved) -> dict:
    events = saved if isinstance(saved, list) else [saved]
    res = next((e for e in reversed(events) if e.get("type") == "result"), {})
    u = res.get("usage", {})
    return {"text": res.get("result", ""), "cost": res.get("total_cost_usd", 0.0),
            "input_tokens": u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0)
            + u.get("cache_creation_input_tokens", 0), "output_tokens": u.get("output_tokens", 0)}


def parse_json(text: str):
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    body = m.group(1) if m else text
    start = min([i for i in (body.find("["), body.find("{")) if i >= 0] or [0])
    try:
        return json.loads(body[start:])
    except json.JSONDecodeError:
        try:
            return json.JSONDecoder().raw_decode(body[start:])[0]
        except json.JSONDecodeError:
            return None
