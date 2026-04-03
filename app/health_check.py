import asyncio
import sys
import httpx
from app.config import OLLAMA_BASE_URL, OLLAMA_MODEL


async def check_ollama() -> None:
    print(f"\n  Incident Post-Mortem Assistant — Health Check")
    print(f"  {'─' * 50}")
    print(f"  Ollama URL : {OLLAMA_BASE_URL}")
    print(f"  Model      : {OLLAMA_MODEL}")
    print(f"  {'─' * 50}\n")

    async with httpx.AsyncClient(timeout=5.0) as client:

        # 1. Check if Ollama is reachable at all
        print("  [1/3] Pinging Ollama...")
        try:
            resp = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            resp.raise_for_status()
            print("        OK — Ollama is running\n")
        except httpx.ConnectError:
            print(f"        FAIL — Cannot connect to {OLLAMA_BASE_URL}")
            print("        Make sure Ollama is running: `ollama serve`\n")
            sys.exit(1)
        except httpx.HTTPStatusError as e:
            print(f"        FAIL — HTTP {e.response.status_code}\n")
            sys.exit(1)

        # 2. Check if the configured model exists
        print("  [2/3] Checking model availability...")
        data = resp.json()
        available = [m["name"] for m in data.get("models", [])]

        model_found = any(
            m == OLLAMA_MODEL or m.startswith(OLLAMA_MODEL + ":")
            for m in available
        )

        if not model_found:
            print(f"        FAIL — Model '{OLLAMA_MODEL}' not found locally")
            if available:
                print(f"        Available models: {', '.join(available)}")
            else:
                print("        No models pulled yet.")
            print(f"\n        Pull it with: `ollama pull {OLLAMA_MODEL}`\n")
            sys.exit(1)

        print(f"        OK — '{OLLAMA_MODEL}' is available\n")

        # 3. Send a minimal test prompt to confirm the model responds
        print("  [3/3] Sending a test prompt...")
        try:
            resp = await client.post(
                f"{OLLAMA_BASE_URL}/api/generate",
                json={
                    "model": OLLAMA_MODEL,
                    "prompt": "Reply with exactly: READY",
                    "stream": False,
                    "options": {"num_predict": 10},
                },
                timeout=30.0,
            )
            resp.raise_for_status()
            reply = resp.json().get("response", "").strip()
            print(f"        OK — Model replied: \"{reply}\"\n")
        except Exception as e:
            print(f"        FAIL — Model did not respond: {e}\n")
            sys.exit(1)

    print("  All checks passed. Ready for Phase 2.\n")


if __name__ == "__main__":
    asyncio.run(check_ollama())