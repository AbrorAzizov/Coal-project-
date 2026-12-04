"""Parse ddl.sql into one chunk per table (no third-party dependencies)."""
import json
import re
import urllib.request
from pathlib import Path

CACHE_PATH = Path("data/schema_index.json")


def parse_ddl(text: str) -> dict:
    tables = {}
    for chunk in re.split(r"(?im)^(?=create table )", text):
        m = re.match(r"(?i)create table\s+([\w.]+)", chunk)
        if not m:
            continue
        name = m.group(1).split(".")[-1]
        summary = re.search(r"-- Jadval:(.*)", chunk)
        keywords = re.search(r"-- Kalit so'zlar:(.*)", chunk)
        columns = re.findall(r"(?m)^    (\w+)\s+\S", chunk)
        tables[name] = {
            "summary": summary.group(1).strip() if summary else "",
            "keywords": keywords.group(1).strip() if keywords else "",
            "columns": columns,
            "ddl": chunk.strip(),
        }
    return tables


def load_index(path: str = "ddl.sql") -> dict:
    return parse_ddl(Path(path).read_text(encoding="utf-8"))


def refresh_index(path: str = "ddl.sql", url: str = "") -> dict:
    """Download the newest .sql (if url is set), rebuild the index, cache it as JSON."""
    if url:
        urllib.request.urlretrieve(url, path)
    tables = load_index(path)
    CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    CACHE_PATH.write_text(json.dumps(tables, ensure_ascii=False), encoding="utf-8")
    return tables


def table_list_for_prompt(tables: dict) -> str:
    return "\n".join(f"- {n}: {t['summary']}" for n, t in tables.items())
