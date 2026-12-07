"""Backward-compatible imports from app.infrastructure.db."""
from .infrastructure.db import MAX_ROWS, run_select, update_record

__all__ = ["MAX_ROWS", "run_select", "update_record"]
