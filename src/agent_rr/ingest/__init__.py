"""Trace ingestion: parse existing formats, never capture your own."""

from .detect import detect_format, load_session

__all__ = ["detect_format", "load_session"]
