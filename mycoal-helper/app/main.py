import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()

from .agent import run_claude  # noqa: E402
from .mock_agent import run_mock  # noqa: E402
from .schema_index import refresh_index, table_list_for_prompt  # noqa: E402
from .tools import execute_tool  # noqa: E402

STATE = {"tables": {}, "system": ""}
BASE = Path(__file__).resolve().parent


def llm_mode() -> str:
    mode = os.getenv("LLM_MODE", "auto").lower()
    if mode == "auto":
        return "claude" if os.getenv("ANTHROPIC_API_KEY") else "mock"
    return mode


def rebuild():
    """Re-download (optional) and re-parse the schema, then rebuild the system prompt."""
    tables = refresh_index(os.getenv("SCHEMA_PATH", "ddl.sql"), os.getenv("SCHEMA_URL", ""))
    prompt = Path("system_prompt.txt").read_text(encoding="utf-8")
    STATE["tables"] = tables
    STATE["system"] = prompt + "\n\nTABLES:\n" + table_list_for_prompt(tables)
    return len(tables)


@asynccontextmanager
async def lifespan(app: FastAPI):
    rebuild()
    from apscheduler.schedulers.background import BackgroundScheduler

    sched = BackgroundScheduler()
    sched.add_job(rebuild, "cron", hour=int(os.getenv("SCHEMA_REFRESH_HOUR", "3")))
    sched.start()
    yield
    sched.shutdown(wait=False)


app = FastAPI(title="MyCoal Project Helper", lifespan=lifespan)


class Ask(BaseModel):
    message: str


@app.get("/health")
def health():
    return {"status": "ok", "llm_mode": llm_mode(), "tables_indexed": len(STATE["tables"])}


@app.post("/admin/refresh-schema")
def refresh():
    return {"tables_indexed": rebuild()}


@app.post("/ask")
def ask(body: Ask):
    text = body.message.strip()
    if not text:
        raise HTTPException(400, "message is empty")
    tables = STATE["tables"]
    try:
        if llm_mode() == "claude":
            answer, trace = run_claude(text, tables, STATE["system"])
        else:
            answer, trace = run_mock(text, tables, lambda n, a: execute_tool(n, a, tables, text))
    except Exception as e:
        raise HTTPException(502, f"{type(e).__name__}: {e}")
    return {"answer": answer, "mode": llm_mode(), "trace": trace}


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
