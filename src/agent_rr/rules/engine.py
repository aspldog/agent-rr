"""Rule engine: run declarative failure-pattern checks over a Session."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable

from ..models import Session


class Severity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class Finding:
    rule_id: str
    severity: Severity
    title: str
    detail: str
    event_seqs: list[int] = field(default_factory=list)


RuleFn = Callable[[Session], list[Finding]]


@dataclass
class Rule:
    id: str
    description: str
    check: RuleFn


class RuleEngine:
    def __init__(self, rules: list[Rule]):
        self.rules = rules

    def run(self, session: Session) -> list[Finding]:
        findings: list[Finding] = []
        for rule in self.rules:
            try:
                findings.extend(rule.check(session))
            except Exception as exc:  # one broken rule must not kill the report
                findings.append(Finding(
                    rule_id=rule.id,
                    severity=Severity.INFO,
                    title=f"rule '{rule.id}' failed internally",
                    detail=str(exc),
                ))
        severity_order = {Severity.CRITICAL: 0, Severity.WARNING: 1, Severity.INFO: 2}
        findings.sort(key=lambda f: (severity_order[f.severity], f.rule_id))
        return findings
