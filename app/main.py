"""
Phase 4: FastAPI application.
Run with: uvicorn app.main:app --reload
"""

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.services.ollama import OllamaService
from app.services.storage import StorageService

app = FastAPI(title="Incident Post-Mortem Assistant", version="1.0.0")

_ollama = OllamaService()
_storage = StorageService()

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


# ── Request / Response schemas ────────────────────────────────────────────────

class AnalyzeRequest(BaseModel):
    notes: str


# ── Routes ───────────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def index():
    return (STATIC_DIR / "index.html").read_text(encoding="utf-8")


@app.post("/api/analyze")
async def analyze(req: AnalyzeRequest):
    """
    Analyze raw incident notes and return a structured post-mortem.
    Streams the raw model output token-by-token, then saves and returns
    the full structured record.
    """
    if not req.notes.strip():
        raise HTTPException(status_code=422, detail="Incident notes cannot be empty")

    async def event_stream():
        # Phase 1: stream the raw LLM tokens so the UI shows live progress
        collected = []
        try:
            import httpx
            from app.config import OLLAMA_BASE_URL, OLLAMA_MODEL
            from app.prompts import load_system_prompt

            payload = {
                "model": OLLAMA_MODEL,
                "system": load_system_prompt(),
                "prompt": f"Incident notes:\n\n{req.notes.strip()}",
                "stream": True,
                "format": "json",
                "options": {"temperature": 0.2, "num_predict": 2048},
            }

            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "POST", f"{OLLAMA_BASE_URL}/api/generate", json=payload
                ) as resp:
                    resp.raise_for_status()
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        chunk = json.loads(line)
                        token = chunk.get("response", "")
                        if token:
                            collected.append(token)
                            yield f"data: {json.dumps({'type': 'token', 'token': token})}\n\n"
                        if chunk.get("done"):
                            break

        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"
            return

        # Phase 2: parse, validate, save, return the full record
        try:
            from app.services.ollama import _extract_json
            from app.models import PostMortem

            raw_response = "".join(collected)
            json_str = _extract_json(raw_response)
            data = json.loads(json_str)
            pm = PostMortem.model_validate(data)
            record = await _storage.save(pm, req.notes)

            yield f"data: {json.dumps({'type': 'result', 'record': {
                'id': record.id,
                'title': record.title,
                'severity': record.severity,
                'summary': record.summary,
                'timeline': [e.model_dump() for e in record.timeline],
                'root_cause': record.root_cause,
                'contributing_factors': record.contributing_factors,
                'impact': record.impact,
                'resolution': record.resolution,
                'action_items': [a.model_dump() for a in record.action_items],
                'lessons_learned': record.lessons_learned,
                'md_path': record.md_path,
                'json_path': record.json_path,
                'created_at': record.created_at.isoformat(),
            }})}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': f'Parse/save failed: {e}'})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/api/history")
async def history():
    """List all saved post-mortems, newest first."""
    records = await _storage.list_all()
    return {"records": records}


@app.get("/api/postmortem/{record_id}")
async def get_postmortem(record_id: int):
    """Fetch a full post-mortem by ID."""
    record = await _storage.get_by_id(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="Post-mortem not found")
    return record.model_dump()


@app.get("/api/postmortem/{record_id}/export")
async def export_postmortem(record_id: int, format: str = "md"):
    """Download the MD or JSON export file."""
    record = await _storage.get_by_id(record_id)
    if not record:
        raise HTTPException(status_code=404, detail="Post-mortem not found")

    if format == "md":
        path = Path(record.md_path) if record.md_path else None
        media_type = "text/markdown"
    elif format == "json":
        path = Path(record.json_path) if record.json_path else None
        media_type = "application/json"
    else:
        raise HTTPException(status_code=400, detail="format must be 'md' or 'json'")

    if not path or not path.exists():
        raise HTTPException(status_code=404, detail="Export file not found")

    return FileResponse(path, media_type=media_type, filename=path.name)


@app.delete("/api/postmortem/{record_id}")
async def delete_postmortem(record_id: int):
    """Delete a post-mortem record from the DB."""
    deleted = await _storage.delete(record_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Post-mortem not found")
    return {"deleted": True, "id": record_id}