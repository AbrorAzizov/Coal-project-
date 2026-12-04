"""Tool definitions for Claude and the function that executes them."""
import json

from .guard import check_select, check_update_target

TOOLS = [
    {
        "name": "get_table_schema",
        "description": "Get the full DDL with Uzbek column comments for the given tables. Call this before writing SQL.",
        "input_schema": {
            "type": "object",
            "properties": {"tables": {"type": "array", "items": {"type": "string"}}},
            "required": ["tables"],
        },
    },
    {
        "name": "run_select",
        "description": "Run ONE read-only PostgreSQL SELECT query (max 200 rows). Returns JSON {columns, rows}.",
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "update_record",
        "description": "Update ONE column of ONE row by id. Use only when the employee explicitly asks to change data.",
        "input_schema": {
            "type": "object",
            "properties": {
                "table": {"type": "string"},
                "id": {"type": "integer"},
                "column": {"type": "string"},
                "value": {"type": "string"},
            },
            "required": ["table", "id", "column", "value"],
        },
    },
]


def execute_tool(name: str, args: dict, tables: dict, user_text: str = "") -> str:
    try:
        if name == "get_table_schema":
            found = [tables[t]["ddl"] for t in args.get("tables", []) if t in tables]
            return "\n\n".join(found) or "No such tables."
        if name == "run_select":
            from . import db  # imported lazily so tests run without psycopg
            return db.run_select(check_select(args["sql"]))
        if name == "update_record":
            from . import db
            check_update_target(tables, args["table"], args["column"])
            return db.update_record(args["table"], int(args["id"]), args["column"], str(args["value"]), user_text)
        return f"Unknown tool: {name}"
    except Exception as e:  # the model reads this and can fix its query
        return json.dumps({"error": str(e)})
