"""Failure-pattern detection rules."""

from .engine import Finding, RuleEngine, Severity
from .builtin import BUILTIN_RULES

__all__ = ["Finding", "RuleEngine", "Severity", "BUILTIN_RULES"]
