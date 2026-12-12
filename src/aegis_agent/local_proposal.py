"""Ask a local llama.cpp model for a single projection, never an executable statement."""
import json
import re
from urllib.request import Request, urlopen

MODEL = "Qwen2.5-Coder-0.5B-Instruct"
PROMPT = (
    "Fix a SQL transformation bug. The EUR branch multiplies an amount already expressed in cents by 100. "
    "Remove the entire currency conversion. Available columns: currency, amount_minor, case_id. "
    "Return just the unmodified monetary column name as the replacement SQL expression. No code fences."
)


def projection(text: str) -> str:
    match = re.fullmatch(r"(?:select\s+)?(amount_minor|currency|case_id)", text.strip(), re.IGNORECASE | re.ASCII)
    if not match:
        raise ValueError("Expected one input column. No SQL was executed from the model response.")
    return match.group(1).lower()


def suggest() -> tuple[str, str]:
    body = {"messages": [{"role": "user", "content": PROMPT}], "temperature": 0, "max_tokens": 65, "model": MODEL}
    request = Request("http://127.0.0.1:18691/v1/chat/completions", data=json.dumps(body).encode(),
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=30) as response:
        payload = json.load(response)
    if payload.get("model") != MODEL:
        raise ValueError("Local model alias mismatch. Check the llama-server command.")
    text = payload["choices"][0]["message"]["content"]
    return projection(text), text

