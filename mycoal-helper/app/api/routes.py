import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..services.agent import run_claude
from ..services.gemini_agent import run_gemini
from ..services.mock_agent import run_mock
from ..services.tools import execute_tool

router = APIRouter()
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"


class Ask(BaseModel):
    message: str


def _llm_mode() -> str:
    mode = os.getenv("LLM_MODE", "gemini").lower()
    return "gemini" if mode == "auto" else mode


@router.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@router.get("/health")
def health(request: Request):
    mode = _llm_mode()
    ready = (
        bool(os.getenv("GEMINI_API_KEY")) if mode == "gemini"
        else bool(os.getenv("ANTHROPIC_API_KEY")) if mode == "claude"
        else mode == "mock"
    )
    return {
        "status": "ok",
        "llm_mode": mode,
        "llm_ready": ready,
        "tables_indexed": len(getattr(request.app.state, "tables", {})),
    }


@router.post("/admin/refresh-schema")
def refresh_schema(request: Request):
    return {"tables_indexed": request.app.state.rebuild_schema()}


@router.post("/ask")
def ask(body: Ask, request: Request):
    text = body.message.strip()
    if not text:
        raise HTTPException(400, "message is empty")

    mode = _llm_mode()
    tables = getattr(request.app.state, "tables", {})
    system = getattr(request.app.state, "system", "")
    try:
        if mode == "gemini":
            answer, trace = run_gemini(text, tables, system)
        elif mode == "claude":
            from ..services.agent import run_claude

            answer, trace = run_claude(text, tables, system)
        elif mode == "mock":
            answer, trace = run_mock(
                text, tables,
                lambda name, args: execute_tool(
                    name, args, tables, text, mock_fallback=True,
                ),
            )
        else:
            raise HTTPException(500, f"Unsupported LLM_MODE: {mode}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(502, f"{type(e).__name__}: {e}") from e
    return {"answer": answer, "mode": mode, "trace": trace}
