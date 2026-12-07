"""Backward-compatible imports from app.core.schema_index."""
from .core.schema_index import (
    CACHE_PATH,
    load_index,
    parse_ddl,
    refresh_index,
    table_list_for_prompt,
)

__all__ = [
    "CACHE_PATH",
    "load_index",
    "parse_ddl",
    "refresh_index",
    "table_list_for_prompt",
]
