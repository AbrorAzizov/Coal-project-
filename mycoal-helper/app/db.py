import json
import os

import psycopg
from psycopg import sql

MAX_ROWS = 200


def run_select(query: str) -> str:
    with psycopg.connect(
        os.environ["DB_READ_URL"],
        options="-c default_transaction_read_only=on -c statement_timeout=10000",
    ) as conn:
        cur = conn.execute(query)
        cols = [d.name for d in cur.description]
        rows = cur.fetchmany(MAX_ROWS)
    return json.dumps({"columns": cols, "rows": rows}, default=str, ensure_ascii=False)


def update_record(table: str, row_id: int, column: str, value: str, requested_text: str = "") -> str:
    with psycopg.connect(os.environ["DB_WRITE_URL"]) as conn:
        target = sql.Identifier("public", table)
        col = sql.Identifier(column)
        old = conn.execute(
            sql.SQL("SELECT {} FROM {} WHERE id = %s").format(col, target), (row_id,)
        ).fetchone()
        if old is None:
            return json.dumps({"updated": 0, "error": f"no row with id={row_id}"})
        has_updated = conn.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_schema='public' "
            "AND table_name=%s AND column_name='datetime_updated'", (table,)
        ).fetchone()
        set_part = sql.SQL("{} = %s").format(col)
        if has_updated:
            set_part = sql.SQL("{}, datetime_updated = now()").format(set_part)
        conn.execute(
            sql.SQL("UPDATE {} SET {} WHERE id = %s").format(target, set_part), (value, row_id)
        )
        conn.execute(
            "INSERT INTO public.audit_log (table_name,row_id,column_name,old_value,new_value,requested_text) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            (table, row_id, column, None if old[0] is None else str(old[0]), value, requested_text),
        )
    return json.dumps({"updated": 1, "old_value": old[0], "new_value": value}, default=str, ensure_ascii=False)
