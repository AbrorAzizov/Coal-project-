import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

load_dotenv()

from .api.routes import router  # noqa: E402
from .core.schema_index import refresh_index, table_list_for_prompt  # noqa: E402

BASE = Path(__file__).resolve().parent
PROJECT_ROOT = BASE.parent


def rebuild(app: FastAPI) -> int:
    """Re-download (optional) and re-parse the schema, then rebuild the system prompt."""
    schema_path = Path(os.getenv("SCHEMA_PATH", "ddl.sql"))
    if not schema_path.is_absolute():
        schema_path = PROJECT_ROOT / schema_path
    tables = refresh_index(str(schema_path), os.getenv("SCHEMA_URL", ""))
    prompt = (PROJECT_ROOT / "system_prompt.txt").read_text(encoding="utf-8")
    app.state.tables = tables
    app.state.system = prompt + "\n\nTABLES:\n" + table_list_for_prompt(tables)
    return len(tables)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.rebuild_schema = lambda: rebuild(app)
    rebuild(app)
    from apscheduler.schedulers.background import BackgroundScheduler

    scheduler = BackgroundScheduler()
    scheduler.add_job(
        rebuild,
        "cron",
        args=[app],
        hour=int(os.getenv("SCHEMA_REFRESH_HOUR", "3")),
    )
    scheduler.start()
    yield
    scheduler.shutdown(wait=False)


app = FastAPI(title="MyCoal Project Helper", lifespan=lifespan)
app.include_router(router)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
