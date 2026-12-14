"""In-memory history for a synthetic runner with one equality assertion per case.

Each input is a local record. Expose only sanitized citations and decisions.
The fixture supplies verified citations and freshness, never inferred from age.
"""
from collections.abc import Iterable
from dataclasses import dataclass, fields
import re


@dataclass(frozen=True)
class Check:
    project: str
    case: str
    contract: str
    expected: str
    source: str  # Revision plus identity of the relevant uncommitted edits.
    test: str
    fixture: str
    target: str
    environment: str
    inputs: str
    state: str


@dataclass(frozen=True)
class Attempt:
    run: str
    time: int  # Ordered fixture timestamps.
    check: Check
    result: str
    selected: int
    executed: int
    exit_code: int | None
    actual: str | None
    evidence: str
    trigger: str = ''
    retest_of: str = ''


@dataclass(frozen=True)
class Citation:
    run: str
    time: int
    evidence: str


@dataclass(frozen=True)
class Review:
    # A reference to a prior failure selects a regression, never a current verdict.
    lessons: tuple[str, ...]
    reused: Citation | None
    reason: str


def review(check: Check, history: Iterable[Attempt], *, verified: set[tuple[Check, Citation]],
           fresh: bool, rerun: bool = False, excluded: bool = False) -> Review:
    """Review a single criterion. No execution, persistence or permission changes."""
    if excluded:
        return Review((), None, 'excluded')
    if not all(getattr(check, field.name).strip() for field in fields(check)):
        return Review((), None, 'incomplete conditions')

    related = [a for a in history if a.check.project == check.project
               and a.check.case == check.case and a.check.contract == check.contract
               and a.check.inputs == check.inputs and a.check.state == check.state]
    # Only the synthetic runner's public aliases may leave this local record.
    failures = {a for a in related if a.result == 'failed'}
    lessons = tuple(sorted({a.run for a in failures
                            if re.fullmatch(r'run-[0-9]+', a.run) and a.trigger.strip()}))
    if rerun or not fresh:
        return Review(lessons, None, 'fresh observation required')
    matching = {a for a in related if a.check == check}
    if not matching:
        return Review(lessons, None, 'no matching conditions')
    if any(not re.fullmatch(r'run-[0-9]+', a.run) or a.time <= 0 for a in matching):
        return Review(lessons, None, 'missing provenance')
    if any(a.result == 'failed' for a in matching):
        return Review(lessons, None, 'unresolved failure')

    latest = max(a.time for a in matching)
    candidates = {a for a in matching if a.time == latest}
    if len(candidates) != 1 or len({a.run for a in matching}) != len(matching):
        return Review(lessons, None, 'ambiguous attempts')
    attempt = candidates.pop()
    if attempt.retest_of:
        original = [a for a in failures if a.run == attempt.retest_of]
        if (len(original) != 1 or attempt.run == attempt.retest_of
                or not 0 < original[0].time < attempt.time):
            return Review(lessons, None, 'unlinked retest')
    citation = Citation(attempt.run, attempt.time, attempt.evidence)
    if (attempt.result != 'passed' or attempt.selected != 1 or attempt.executed != 1
            or attempt.exit_code != 0 or attempt.actual != check.expected
            or not re.fullmatch(r'trace-[0-9]+', attempt.evidence)
            or (check, citation) not in verified):
        return Review(lessons, None, 'unverified assertion')
    return Review(lessons, citation, 'matching evidence')


def counts(current: Iterable[Attempt], reviews: dict[Check, Review]) -> tuple[int, int]:
    """Count distinct executions now and reused criteria. A current attempt takes priority."""
    attempts = list(current)
    attempted = {a.check for a in attempts}
    executed = {(a.run, a.check) for a in attempts if a.executed == 1}
    reused = {case for case, result in reviews.items() if result.reused is not None}
    return len(executed), len(reused - attempted)
