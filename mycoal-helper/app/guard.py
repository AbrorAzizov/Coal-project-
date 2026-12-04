"""SQL safety checks (no third-party dependencies)."""
import re

FORBIDDEN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|grant|revoke|truncate|copy|call|do|"
    r"execute|vacuum|pg_sleep|pg_read_file|pg_ls_dir|dblink|lo_import|lo_export)\b",
    re.I,
)


def check_select(sql: str) -> str:
    """Return the cleaned query or raise ValueError."""
    q = sql.strip().rstrip(";").strip()
    if not q:
        raise ValueError("empty query")
    if ";" in q:
        raise ValueError("only one statement is allowed")
    if "--" in q or "/*" in q:
        raise ValueError("comments are not allowed in queries")
    if not re.match(r"(?is)^(select|with)\b", q):
        raise ValueError("only SELECT queries are allowed")
    if FORBIDDEN.search(q):
        raise ValueError("query contains a forbidden keyword")
    return q


def check_update_target(tables: dict, table: str, column: str) -> None:
    if table not in tables:
        raise ValueError(f"unknown table: {table}")
    if column not in tables[table]["columns"]:
        raise ValueError(f"unknown column: {table}.{column}")
    if column in {"id", "pinfl", "datetime_created", "datetime_updated"}:
        raise ValueError(f"column {column} cannot be changed by the agent")
