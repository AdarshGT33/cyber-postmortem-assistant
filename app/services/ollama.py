"""
Phase 2: Ollama service + prompt engine.
Sends incident notes to a local Ollama model and parses the response
into a validated PostMortem Pydantic model.

Smoke-test:
    cd postmortem-assistant
    echo "DB was down for 45 min, users couldnt log in, turned out redis OOM killed" | python -m app.services.ollama
"""

import asyncio
import json
import re
import sys
from pathlib import Path

import httpx

from app.config import OLLAMA_BASE_URL, OLLAMA_MODEL
from app.models import PostMortem

PROMPT_PATH = Path(__file__).parent.parent / "prompts" / "postmortem.txt"


def _load_system_prompt() -> str:
    return PROMPT_PATH.read_text(encoding="utf-8").strip()


def _extract_json(text: str) -> str:
    """
    Pull the first {...} block from the model response.
    Models sometimes wrap JSON in markdown fences despite being told not to.
    """
    text = text.strip()

    # strip ```json ... ``` fences if present
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        return fenced.group(1)

    # find outermost { ... }
    start = text.find("{")
    if start == -1:
        raise ValueError("No JSON object found in model response")

    depth = 0
    for i, ch in enumerate(text[start:], start=start):
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]

    raise ValueError("Unclosed JSON object in model response")


class OllamaService:
    def __init__(
        self,
        base_url: str = OLLAMA_BASE_URL,
        model: str = OLLAMA_MODEL,
        timeout: float = 120.0,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._system_prompt = _load_system_prompt()

    async def analyze(self, raw_notes: str) -> PostMortem:
        """
        Send incident notes to Ollama, parse the JSON response,
        validate against the PostMortem schema, and return the model.
        Raises on network error, bad JSON, or schema mismatch.
        """
        if not raw_notes.strip():
            raise ValueError("Incident notes cannot be empty")

        payload = {
            "model": self.model,
            "system": self._system_prompt,
            "prompt": f"Incident notes:\n\n{raw_notes.strip()}",
            "stream": False,
            "format": "json",          # Ollama JSON mode — constrains output tokens
            "options": {
                "temperature": 0.2,    # low temp = consistent structured output
                "num_predict": 2048,
            },
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                resp = await client.post(
                    f"{self.base_url}/api/generate",
                    json=payload,
                )
                resp.raise_for_status()
            except httpx.ConnectError:
                raise ConnectionError(
                    f"Cannot reach Ollama at {self.base_url}. Is `ollama serve` running?"
                )
            except httpx.HTTPStatusError as e:
                raise RuntimeError(f"Ollama returned HTTP {e.response.status_code}: {e.response.text}")

        raw_response: str = resp.json().get("response", "")

        if not raw_response.strip():
            raise RuntimeError("Ollama returned an empty response")

        try:
            json_str = _extract_json(raw_response)
            data = json.loads(json_str)
        except (ValueError, json.JSONDecodeError) as e:
            raise RuntimeError(f"Failed to parse JSON from model response: {e}\n\nRaw response:\n{raw_response[:500]}")

        try:
            return PostMortem.model_validate(data)
        except Exception as e:
            raise RuntimeError(f"Model output did not match PostMortem schema: {e}")


async def _smoke_test(notes: str) -> None:
    print("\n  Phase 2 — Ollama Service Smoke Test")
    print(f"  {'─' * 50}")
    print(f"  Model : {OLLAMA_MODEL}")
    print(f"  Notes : {notes[:80]}{'...' if len(notes) > 80 else ''}")
    print(f"  {'─' * 50}\n")
    print("  Sending to Ollama (this may take 15-30s)...\n")

    svc = OllamaService()
    pm = await svc.analyze(notes)

    print(f"  Title    : {pm.title}")
    print(f"  Severity : {pm.severity}")
    print(f"  Summary  : {pm.summary}")
    print(f"\n  Timeline ({len(pm.timeline)} events):")
    for e in pm.timeline:
        print(f"    {e.time:>10}  {e.event}")
    print(f"\n  Root cause : {pm.root_cause}")
    print(f"\n  Action items ({len(pm.action_items)}):")
    for a in pm.action_items:
        print(f"    [{a.priority.upper():6}]  {a.what}  (owner: {a.owner})")
    print("\n  Schema validation passed. Phase 2 complete.\n")


if __name__ == "__main__":
    notes = sys.stdin.read() if not sys.stdin.isatty() else (
        "API gateway started returning 502s at 03:14 UTC. "
        "On-call was paged at 03:19. Root cause was a bad deploy at 03:10 "
        "that introduced a null pointer exception in the auth middleware. "
        "Rolled back at 03:45. ~800 users affected. No data loss."
    )
    asyncio.run(_smoke_test(notes))