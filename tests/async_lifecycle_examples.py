"""Host-only examples. The fixture controls event delivery and settles each Future inline."""
from collections.abc import Callable, Iterable
from concurrent.futures import Future
from dataclasses import dataclass
from itertools import chain


@dataclass(frozen=True)
class Event:
    ms: int
    owner: str
    request: str | None
    source: str
    kind: str
    success: bool
    text: str


def check_completion(history: list[Event], dispatch: Callable[[], Iterable[Event]],
                     read_value: Callable[[], str | None], *, owner: str, request: str,
                     source: str, expected: str, deadline_ms: int) -> str:
    """Dispatch may append inline events to history. Its return supplies later events.

    The fixture uses one elapsed clock and an observation budget. Read the settled
    control separately, with None indicating a missing observation.
    """
    if not owner or not request or not source:
        return 'blocked'
    cursor = len(history)
    later = dispatch()
    for event in chain(history[cursor:], later):
        if event.ms > deadline_ms:
            break
        if (event.owner != owner or event.request != request or event.source != source
                or event.kind != 'complete'):
            continue
        if not event.success:
            return 'failed'
        observed = read_value()
        if observed is None:
            return 'blocked'
        return 'passed' if observed == expected else 'failed'
    return 'blocked'


class Request:
    """One invocation. A superseded grant skips the service and resolves to None.

    Once started, the service delivers its own value or error to the caller, even
    if the page has since lost ownership. Denial rejects with PermissionError.
    """
    def __init__(self):
        self.permission: Future[bool] = Future()
        self.location: Future[str] = Future()
        self.outcome: Future[str | None] = Future()


class LocationPage:
    """Synthetic visible-only page. Each start supersedes all earlier actions."""
    def __init__(self):
        self.visible = True
        self.destroyed = False
        self.current: Request | None = None
        self.started: list[Request] = []
        self.service_calls: list[Request] = []
        self.released: list[Request] = []
        self.writes: list[tuple[str, object]] = []

    def hide(self):
        self.visible = False
        if self.current is not None:
            self.writes.append(('loading', False))
        self.current = None

    def show(self):
        if not self.destroyed:
            self.visible = True

    def destroy(self):
        self.hide()
        self.destroyed = True

    def start(self) -> Request:
        if not self.visible:
            raise RuntimeError('page is inactive')
        request = Request()
        self.started.append(request)
        self.current = request
        self.writes.append(('loading', True))
        request.permission.add_done_callback(lambda grant: self._permission(request, grant))
        return request

    def _permission(self, request: Request, grant: Future[bool]):
        error = grant.exception()
        if error is None and not grant.result():
            error = PermissionError('denied')
        if error is not None or self.current is not request:
            self._finish(request, 'permission', None, error)
            return
        self.service_calls.append(request)
        request.location.add_done_callback(lambda result: self._location(request, result))

    def _location(self, request: Request, result: Future[str]):
        error = result.exception()
        value = result.result() if error is None else None
        self._finish(request, 'getCurrentLocation', value, error)

    def _finish(self, request: Request, source: str, value: str | None,
                error: BaseException | None):
        self.released.append(request)
        if self.current is request:
            self.writes.append((source, error if error is not None else value))
            self.writes.append(('loading', False))
            self.current = None
        if error is not None:
            request.outcome.set_exception(error)
        else:
            request.outcome.set_result(value)
