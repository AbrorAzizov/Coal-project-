"""Tool definitions and dispatch for agent implementations."""
import json

from ..core.guard import check_select, check_update_target

TOOLS = [
    {
        "name": "get_table_schema",
        "description": "Get the full DDL with Uzbek column comments for the given tables.",
        "input_schema": {
            "type": "object",
            "properties": {"tables": {"type": "array", "items": {"type": "string"}}},
            "required": ["tables"],
        },
    },
    {
        "name": "run_select",
        "description": "Run ONE read-only PostgreSQL SELECT query (max 200 rows).",
        "input_schema": {
            "type": "object",
            "properties": {"sql": {"type": "string"}},
            "required": ["sql"],
        },
    },
    {
        "name": "update_record",
        "description": "Update ONE column of ONE row by id when the employee explicitly asks.",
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


def execute_tool(name: str, args: dict, tables: dict, user_text: str = "", mock_fallback: bool = False) -> str:
    try:
        if name == "get_table_schema":
            found = [tables[t]["ddl"] for t in args.get("tables", []) if t in tables]
            return "\n\n".join(found) or "No such tables."
        if name == "run_select":
            from ..infrastructure import db
            return db.run_select(check_select(args["sql"]), mock_fallback=mock_fallback)
        if name == "update_record":
            from ..infrastructure import db
            check_update_target(tables, args["table"], args["column"])
            return db.update_record(
                args["table"], int(args["id"]), args["column"], str(args["value"]),
                user_text, mock_fallback=mock_fallback,
            )
        return f"Unknown tool: {name}"
    except Exception as e:
        return json.dumps({"error": str(e)})
