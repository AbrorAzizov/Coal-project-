"""Run: python -m unittest discover -s tests -v   (no packages needed)"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.core.guard import check_select, check_update_target
from app.services.mock_agent import detect_language, find_org, run_mock
from app.core.schema_index import load_index
from app.infrastructure import db
from app.services.gemini_agent import _gemini_schema, run_gemini

TABLES = load_index(str(Path(__file__).resolve().parent.parent / "ddl.sql"))


class Parser(unittest.TestCase):
    def test_counts(self):
        self.assertEqual(len(TABLES), 110)

    def test_org(self):
        o = TABLES["organization"]
        self.assertIn("organization_director", o["columns"])
        self.assertIn("tashkilotlar", o["summary"])


class Guard(unittest.TestCase):
    def test_ok(self):
        self.assertTrue(check_select("SELECT COUNT(*) FROM public.personal_check WHERE status='WORKING';"))
        self.assertTrue(check_select("WITH a AS (SELECT 1) SELECT * FROM a"))

    def test_bad(self):
        for bad in ["DELETE FROM x", "SELECT 1; DROP TABLE x", "update a set b=1",
                    "SELECT pg_sleep(100)", "SELECT 1 -- x", "", "SELECT * FROM a; SELECT 2"]:
            with self.assertRaises(ValueError, msg=bad):
                check_select(bad)

    def test_update_target(self):
        check_update_target(TABLES, "organization", "organization_director")
        for t, c in [("nope", "x"), ("organization", "nope"), ("organization", "id"), ("personal_check", "pinfl")]:
            with self.assertRaises(ValueError):
                check_update_target(TABLES, t, c)


class MockDatabase(unittest.TestCase):
    def test_select_uses_seed_when_postgres_is_unavailable(self):
        query = (
            "SELECT COUNT(*) AS n FROM public.personal_check "
            "WHERE status = 'WORKING' AND organization_id = 1"
        )
        with patch.dict(os.environ, {"DB_READ_URL": "postgresql://offline"}):
            with patch("app.infrastructure.db.psycopg.connect", side_effect=db.psycopg.OperationalError("offline")):
                result = json.loads(db.run_select(query, mock_fallback=True))
        self.assertGreater(result["rows"][0][0], 0)

    def test_director_lookup_uses_seed_when_postgres_is_unavailable(self):
        query = "SELECT organization_director FROM public.organization WHERE id = 1"
        with patch.dict(os.environ, {"DB_READ_URL": "postgresql://offline"}):
            with patch("app.infrastructure.db.psycopg.connect", side_effect=db.psycopg.OperationalError("offline")):
                result = json.loads(db.run_select(query, mock_fallback=True))
        self.assertEqual(result["rows"], [["Karimov Bobur"]])


class GeminiConfiguration(unittest.TestCase):
    def test_requires_api_key_without_falling_back(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            with self.assertRaisesRegex(RuntimeError, "GEMINI_API_KEY is not configured"):
                run_gemini("question", {}, "")

    def test_gemini_function_schema_uses_api_types(self):
        schema = {
            "type": "object",
            "properties": {
                "sql": {"type": "string"},
                "tables": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["sql", "tables"],
        }
        converted = _gemini_schema(schema)
        self.assertEqual(converted["type"], "OBJECT")
        self.assertEqual(converted["properties"]["tables"]["items"]["type"], "STRING")


class Mock(unittest.TestCase):
    def fake(self, calls):
        def execute(name, args):
            calls.append((name, args))
            if name == "run_select" and "COUNT" in args["sql"]:
                return json.dumps({"columns": ["n"], "rows": [[34]]})
            if name == "run_select" and "organization_director" in args["sql"] and "SELECT id" in args["sql"]:
                return json.dumps({"columns": ["id", "name", "organization_director"], "rows": [[1, "Navoiyazot", "Karimov Bobur"]]})
            if name == "run_select" and "organization_director" in args["sql"]:
                return json.dumps({"columns": ["organization_director"], "rows": [["Karimov Bobur"]]})
            if name == "run_select":
                return json.dumps({"columns": ["date", "value"], "rows": [["2026-11-27", 412.5]]})
            if name == "update_record":
                return json.dumps({"updated": 1})
            return "ok"
        return execute

    def test_language(self):
        self.assertEqual(detect_language("Navoiyazotda nechta odam ishlaydi?"), "uz")
        self.assertEqual(detect_language("Сколько сотрудников работает?"), "ru")
        self.assertEqual(detect_language("How many employees?"), "en")

    def test_org(self):
        self.assertEqual(find_org("Navoiyazotda nechta odam ishlaydi?"), 1)
        self.assertEqual(find_org("Farg'onaazot"), 7)
        self.assertEqual(find_org("Maxam-Chirchiqda"), 2)
        self.assertIsNone(find_org("hello"))

    def test_count_uz(self):
        calls = []
        ans, trace = run_mock("Navoiyazotda nechta odam ishlaydi?", TABLES, self.fake(calls))
        self.assertIn("34", ans)
        self.assertIn("organization_id = 1", calls[-1][1]["sql"])
        self.assertIn("WORKING", calls[-1][1]["sql"])

    def test_count_ru(self):
        ans, _ = run_mock("Сколько сотрудников работает в Navoiyazot?", TABLES, self.fake([]))
        self.assertTrue(ans.startswith("В Navoiyazot"))

    def test_update(self):
        calls = []
        ans, _ = run_mock("Navoiyazot direktori o'zgardi, endi u Aliyev Akmal. Ma'lumotni yangilab qo'y.", TABLES, self.fake(calls))
        upd = [a for n, a in calls if n == "update_record"][0]
        self.assertEqual(upd["value"], "Aliyev Akmal")
        self.assertEqual(upd["id"], 1)
        self.assertIn("Aliyev Akmal", ans)

    def test_query_never_updates(self):
        calls = []
        run_mock("Navoiyazot direktori kim?", TABLES, self.fake(calls))
        self.assertFalse([1 for n, _ in calls if n == "update_record"])

    def test_unrelated(self):
        ans, trace = run_mock("What is the weather?", TABLES, self.fake([]))
        self.assertEqual(trace, [])


if __name__ == "__main__":
    unittest.main()
