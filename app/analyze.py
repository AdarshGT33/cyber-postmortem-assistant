"""
End-to-end CLI runner for Phase 2 + 3.

Usage:
    # pipe notes from stdin
    echo "DB down for 45 min..." | python analyze.py

    # or type interactively (Ctrl+D to submit)
    python analyze.py
"""

import asyncio
import sys

from app.services.ollama import OllamaService
from app.services.storage import StorageService


async def run() -> None:
    if sys.stdin.isatty():
        print("Paste incident notes below. Press Ctrl+D (Linux/Mac) or Ctrl+Z (Windows) when done.\n")

    raw_notes = sys.stdin.read().strip()

    if not raw_notes:
        print("Error: no incident notes provided.", file=sys.stderr)
        sys.exit(1)

    print("\nAnalyzing incident notes...\n", file=sys.stderr)

    ollama = OllamaService()
    storage = StorageService()

    try:
        pm = await ollama.analyze(raw_notes)
    except Exception as e:
        print(f"Error during analysis: {e}", file=sys.stderr)
        sys.exit(1)

    record = await storage.save(pm, raw_notes)

    print(f"  ID       : {record.id}")
    print(f"  Title    : {record.title}")
    print(f"  Severity : {record.severity}")
    print(f"  Summary  : {record.summary}")
    print(f"\n  Saved to DB   : id={record.id}")
    print(f"  Markdown      : {record.md_path}")
    print(f"  JSON          : {record.json_path}")
    print()


if __name__ == "__main__":
    asyncio.run(run())