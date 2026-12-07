"""Backward-compatible imports from app.services.mock_agent."""
from .services.mock_agent import detect_language, find_org, run_mock

__all__ = ["detect_language", "find_org", "run_mock"]
