import json
import os
import re
from pathlib import Path

import psycopg
from psycopg import sql

MAX_ROWS = 200

MOCK_DIRECTORS = {}
MOCK_COUNTS = {}
MOCK_PRICES = {}


def _load_mock_seed() -> None:
    global MOCK_DIRECTORS, MOCK_COUNTS, MOCK_PRICES
    if MOCK_DIRECTORS:
        return
    seed_path = Path(__file__).resolve().parents[2] / "db" / "seed.sql"
    text = seed_path.read_text(encoding="utf-8")

    for org_id, director in re.findall(
        r"\((\d+),\s*now\(\),\s*now\(\),\s*'(?:[^']|'')*',\s*'(?:[^']|'')*',"
        r"\s*'(?:[^']|'')*',\s*'((?:[^']|'')*)'",
        text,
    ):
        MOCK_DIRECTORS[int(org_id)] = director.replace("''", "'")

    MOCK_COUNTS = {}
    personal = text.split("insert into public.personal_check", 1)[1].split("insert into public.argus", 1)[0]
    for org_id, status in re.findall(
        r"\('(?:[^']|'')*',\s*'(?:[^']|'')*',\s*'(?:[^']|'')*',"
        r"\s*'(?:[^']|'')*',\s*(\d+),\s*'(?:[^']|'')*',\s*'(?:[^']|'')*',"
        r"\s*'(?:[^']|'')*',\s*'((?:[^']|'')*)'",
        personal,
    ):
        key = (int(org_id), status)
        MOCK_COUNTS[key] = MOCK_COUNTS.get(key, 0) + 1

    MOCK_PRICES = {}
    for date, kind, value in re.findall(
        r"\('(\d{4}-\d{2}-\d{2})',\s*'([^']+)',\s*([\d.]+)", text
    ):
        key = kind.lower()
        if key not in MOCK_PRICES or date > MOCK_PRICES[key][0]:
            MOCK_PRICES[key] = (date, float(value))


def _mock_select(query: str) -> str:
    _load_mock_seed()
    if "COUNT(*)" in query.upper():
        status_match = re.search(r"status\s*=\s*'([^']+)'", query, re.I)
        org_match = re.search(r"organization_id\s*=\s*(\d+)", query, re.I)
        status = status_match.group(1) if status_match else "WORKING"
        org_id = int(org_match.group(1)) if org_match else None
        if org_id:
            count = MOCK_COUNTS.get((org_id, status), 0)
        else:
            count = sum(value for (oid, st), value in MOCK_COUNTS.items() if st == status)
        return json.dumps({"columns": ["n"], "rows": [[count]]}, ensure_ascii=False)
    if "organization_director" in query:
        org_match = re.search(r"\bid\s*=\s*(\d+)", query, re.I)
        org_id = int(org_match.group(1)) if org_match else None
        if "SELECT id" in query.upper() and org_id:
            names = {
                1: "Navoiyazot", 2: "Maxam-Chirchiq", 3: "Ammofos-Maxam",
                4: "Dehqonobod kaliy zavodi", 5: "Qizilqum fosforit kompleksi",
                6: "Qo'ng'irot soda zavodi", 7: "Farg'onaazot",
                8: "Indorama Kokand Fertilizers and Chemicals",
                9: "BIRINCHI REZINOTEXNIKA ZAVODI", 10: "O'zkimyosanoat",
            }
            return json.dumps({
                "columns": ["id", "name", "organization_director"],
                "rows": [[org_id, names.get(org_id, ""), MOCK_DIRECTORS.get(org_id, "")]],
            }, ensure_ascii=False)
        if org_id:
            return json.dumps({
                "columns": ["organization_director"],
                "rows": [[MOCK_DIRECTORS.get(org_id, "")]],
            }, ensure_ascii=False)
    if "FROM public.argus" in query:
        kind = "karbamid" if "karbamid" in query.lower() else "ammiak"
        price = MOCK_PRICES.get(kind)
        if price:
            return json.dumps({"columns": ["date", "value"], "rows": [[price[0], price[1]]]}, ensure_ascii=False)
    return json.dumps({"columns": [], "rows": []}, ensure_ascii=False)


def run_select(query: str, mock_fallback: bool = False) -> str:
    database_url = os.environ.get("DB_READ_URL")
    if mock_fallback and not database_url:
        return _mock_select(query)
    if mock_fallback:
        try:
            with psycopg.connect(
                database_url,
                connect_timeout=2,
                options="-c default_transaction_read_only=on -c statement_timeout=10000",
            ) as conn:
                cur = conn.execute(query)
                cols = [d.name for d in cur.description]
                rows = cur.fetchmany(MAX_ROWS)
        except psycopg.OperationalError:
            return _mock_select(query)
    else:
        with psycopg.connect(
            os.environ["DB_READ_URL"],
            connect_timeout=5,
            options="-c default_transaction_read_only=on -c statement_timeout=10000",
        ) as conn:
            cur = conn.execute(query)
            cols = [d.name for d in cur.description]
            rows = cur.fetchmany(MAX_ROWS)
    return json.dumps({"columns": cols, "rows": rows}, default=str, ensure_ascii=False)


def update_record(table: str, row_id: int, column: str, value: str, requested_text: str = "", mock_fallback: bool = False) -> str:
    database_url = os.environ.get("DB_WRITE_URL")
    if mock_fallback and not database_url:
        return _update_mock_record(table, row_id, column, value)
    if mock_fallback:
        try:
            with psycopg.connect(database_url, connect_timeout=2) as conn:
                return _update_record(conn, table, row_id, column, value, requested_text)
        except psycopg.OperationalError:
            return _update_mock_record(table, row_id, column, value)
    with psycopg.connect(os.environ["DB_WRITE_URL"], connect_timeout=5) as conn:
        return _update_record(conn, table, row_id, column, value, requested_text)


def _update_mock_record(table: str, row_id: int, column: str, value: str) -> str:
    _load_mock_seed()
    old = MOCK_DIRECTORS.get(row_id)
    if table == "organization" and column == "organization_director" and old is not None:
        MOCK_DIRECTORS[row_id] = value
        return json.dumps({"updated": 1, "old_value": old, "new_value": value}, ensure_ascii=False)
    return json.dumps({"updated": 0, "error": f"no row with id={row_id}"}, ensure_ascii=False)


def _update_record(conn, table: str, row_id: int, column: str, value: str, requested_text: str = "") -> str:
    target = sql.Identifier("public", table)
    col = sql.Identifier(column)
    old = conn.execute(
        sql.SQL("SELECT {} FROM {} WHERE id = %s").format(col, target), (row_id,)
    ).fetchone()
    if old is None:
        return json.dumps({"updated": 0, "error": f"no row with id={row_id}"})
    has_updated = conn.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_schema='public' "
        "AND table_name=%s AND column_name='datetime_updated'", (table,),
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
