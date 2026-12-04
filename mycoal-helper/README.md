# MyCoal Project Helper

FastAPI + PostgreSQL + Claude (tool calling). Ask questions in Uzbek, Russian or English;
the agent finds the right table, runs SQL, and can correct a record when asked.

**Works out of the box with mock data:** with no API key it uses a built-in mock agent that runs
the same tools against a mock Postgres database. Add `ANTHROPIC_API_KEY` to switch to real Claude.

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

## Real AI

Put your key in `.env`:

```
ANTHROPIC_API_KEY=sk-ant-...
LLM_MODE=auto        # claude if a key exists, otherwise mock
```

The header of the page shows which mode is active.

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
question ──> Claude (system prompt + table list)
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
app/main.py          FastAPI routes, daily scheduler
app/agent.py         Claude tool-calling loop
app/mock_agent.py    keyword-based agent for demos without an API key
app/tools.py         tool schemas + executor
app/guard.py         SQL safety checks
app/db.py            PostgreSQL access (read / audited update)
app/schema_index.py  ddl.sql parser
app/static/index.html  chat UI with voice input (Chrome/Edge)
db/seed.sql          mock tables, data, roles
system_prompt.txt    agent instructions
tests/               python -m unittest discover -s tests -v
```

Mock data is invented; the table structures come from your `ddl.sql`.
