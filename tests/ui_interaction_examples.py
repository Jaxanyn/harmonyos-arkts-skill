"""Host-only examples for ArkUI interaction checks. All observations come from fixtures."""
from collections.abc import Callable, Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class View:
    """One synthetic read of the owner and its menu on a shared elapsed clock."""
    ms: int
    owner: str
    value: str | None
    menu_open: bool = False
    options: tuple[str, ...] = ()
    actionable: bool = True
    settled: bool = True  # Independent completion signal, never inferred from value.
    revision: int = 0  # Synthetic count of completed refreshes, not reads.


def check_choice(before: View, choose: Callable[[str], Iterable[View]], *,
                 owner: str, initial: str, expected: str, deadline_ms: int) -> tuple[str, str]:
    """Check selection before refresh and retention across the very next refresh.

    The fixture supplies the observations after dispatch in chronological order.
    The deadline is an observation budget, not a product latency requirement.
    """
    if (initial == expected or before.owner != owner or before.value != initial
            or not before.settled or not before.menu_open or not before.actionable
            or before.options.count(expected) != 1 or before.ms >= deadline_ms):
        return 'blocked', 'blocked'

    selected = None
    for view in choose(expected):
        if view.ms > deadline_ms:
            break
        if view.ms <= before.ms or view.owner != owner:
            continue
        # A later refresh cannot fill a gap in the requested pair of observations.
        wanted_revision = before.revision if selected is None else selected.revision + 1
        if view.revision > wanted_revision:
            break
        if view.revision != wanted_revision or not view.settled or view.value is None:
            continue
        if selected is None:
            if view.menu_open or view.value != expected:
                return 'failed', 'blocked'
            selected = view
        elif view.ms > selected.ms:
            retained = not view.menu_open and view.value == expected
            return 'passed', 'passed' if retained else 'failed'

    return ('blocked', 'blocked') if selected is None else ('passed', 'blocked')


def check_edit(before: View, draft: View, finish: Callable[[], View], *,
               intended: str, expected: str, deadline_ms: int) -> str:
    """The fixture supplies the intended draft and independent expected persisted value.

    After verifying the draft, finish saves or cancels once and reopens the record.
    """
    if (not before.settled or before.value is None or before.value == intended
            or draft.owner != before.owner or not draft.settled or not draft.actionable
            or draft.value != intended or not before.ms < draft.ms < deadline_ms):
        return 'blocked'
    reopened = finish()
    if (reopened.owner != before.owner or not reopened.settled or reopened.value is None
            or not draft.ms < reopened.ms <= deadline_ms):
        return 'blocked'
    return 'passed' if reopened.value == expected else 'failed'
