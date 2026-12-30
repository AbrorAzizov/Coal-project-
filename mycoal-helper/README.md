# MyCoal Project Helper

FastAPI + PostgreSQL + Gemini (tool calling). Ask questions in Uzbek, Russian or English;
the agent finds the right table, runs SQL, and can correct a record when asked.

The app is configured for Gemini. Set `GEMINI_API_KEY` in `.env`; missing credentials produce
a clear error and never switch the app to mock mode automatically.

## Run (VS Code terminal)

```bash
# 1. mock database (Docker): 10 organizations, 210 employees, 60 Argus prices
docker compose up -d db

# 2. Python env
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env

# 3. start
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000 (chat UI) or http://127.0.0.1:8000/docs (API).

No Docker? Install PostgreSQL locally, create a database `mycoal`, run `psql -d mycoal -f db/seed.sql`
as a superuser, and set the ports in `.env` to 5432.

## Gemini API

Create a key in [Google AI Studio](https://aistudio.google.com/apikey) and put it in `.env`:

```
LLM_MODE=gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL=gemini-3.5-flash-lite
```

The UI shows when the key is missing. Claude and mock modes are not selected by default.

## Try these

| Message | What happens |
|---|---|
| Navoiyazotda nechta odam ishlaydi? | `COUNT(*)` on `personal_check`, status `WORKING` (mock data: 31) |
| Сколько сотрудников работает в Navoiyazot? | same query, answer in Russian |
| Navoiyazot direktori kim? | reads `organization.organization_director` |
| Navoiyazot direktori o'zgardi, endi u Aliyev Akmal. Ma'lumotni yangilab qo'y. | updates one row, writes `audit_log` |
| Karbamid narxi qancha? | latest row from `argus` |

The panel on the right shows every tool call and SQL query the agent ran.

## How it works

```
ddl.sql ──parse──> schema index (110 tables, Uzbek comments kept)   [daily job + POST /admin/refresh-schema]
question ──> Gemini (system prompt + table list)
              ├─ get_table_schema(tables)   full DDL of chosen tables
              ├─ run_select(sql)            guarded, read-only role, 10 s timeout, 200 rows
              └─ update_record(table,id,column,value)  parameterized, one row, audit_log
          ──> answer in the employee's language
```

Safety:
- `ai_reader` role can only SELECT; `ai_writer` can only UPDATE `organization`, `personal_check`, `argus` and insert into `audit_log`.
- `app/guard.py` accepts one SELECT/WITH statement and blocks write keywords; updates are validated against the parsed schema (`id`, `pinfl`, timestamps are protected).
- Every change is stored in `audit_log` with old value, new value and the employee's text.

## Use your real database

1. Point `DB_READ_URL` and `DB_WRITE_URL` in `.env` at it (create read-only and limited-write roles first).
2. Replace `ddl.sql`, or set `SCHEMA_URL` to a downloadable `.sql` file. Reindexing runs daily at `SCHEMA_REFRESH_HOUR`.
3. Create the `audit_log` table from `db/seed.sql` in your database.

## Files

```
app/
├── main.py                 application assembly, lifespan and scheduler
├── api/
│   └── routes.py           HTTP routes and request models
├── core/
│   ├── guard.py            SQL safety rules
│   └── schema_index.py     DDL parser and schema cache
├── services/
│   ├── agent.py            Claude tool-calling loop
│   ├── gemini_agent.py     Gemini tool-calling loop
│   ├── mock_agent.py       local keyword-based demo agent
│   └── tools.py            tool schemas and dispatch
├── infrastructure/
│   └── db.py               PostgreSQL read/write integration
└── static/
    └── index.html          chat UI with voice input (Chrome/Edge)

app/agent.py                compatibility shim for app.services.agent
app/guard.py                compatibility shim for app.core.guard
app/schema_index.py         compatibility shim for app.core.schema_index
app/tools.py                compatibility shim for app.services.tools
app/db.py                   compatibility shim for app.infrastructure.db
app/mock_agent.py           compatibility shim for app.services.mock_agent
db/seed.sql                 mock tables, data, roles
ddl.sql                     production schema source
data/schema_index.json      generated schema cache
system_prompt.txt           agent instructions
tests/                      unittest suite
```

### Architecture boundaries

- `api/` owns HTTP-facing models and routes.
- `core/` contains framework-independent safety and schema rules.
- `services/` coordinates agents and tool execution.
- `infrastructure/` contains PostgreSQL integration details.
- Root-level compatibility modules preserve existing imports while callers migrate to the new locations.

Mock data is invented; the table structures come from your `ddl.sql`.
