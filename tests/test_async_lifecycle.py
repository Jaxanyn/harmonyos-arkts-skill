"""Replay synthetic events and complete pending calls in an explicit order."""
from dataclasses import replace
from itertools import product
import unittest
from unittest.mock import Mock

if __package__:
    from .async_lifecycle_examples import Event, LocationPage, check_completion
else:
    from async_lifecycle_examples import Event, LocationPage, check_completion


class EventTests(unittest.TestCase):
    done = Event(2, 'page-2', 'B', 'save', 'complete', True, 'Saved')

    def replay(self, *later, before=(), inline=(), value='new', reads=0):
        history = list(before)

        def send():
            history.extend(inline)
            return iter(later)

        dispatch = Mock(side_effect=send)
        read = Mock(return_value=value)
        result = check_completion(history, dispatch, read, owner='page-2', request='B',
                                  source='save', expected='new', deadline_ms=5)
        dispatch.assert_called_once_with()
        self.assertEqual(history, [*before, *inline])
        self.assertEqual(read.call_count, reads)
        return result

    def test_same_tick_history_cannot_supply_the_completion(self):
        self.assertEqual(self.replay(before=[self.done]), 'blocked')

    def test_missing_correlation_cannot_match_an_empty_identifier(self):
        dispatch = Mock(return_value=[replace(self.done, request='')])
        read = Mock(return_value='new')
        result = check_completion([], dispatch, read, owner='page-2', request='',
                                  source='save', expected='new', deadline_ms=5)
        self.assertEqual(result, 'blocked')
        dispatch.assert_not_called()
        read.assert_not_called()

    def test_inline_completion_before_wait_is_retained(self):
        old = replace(self.done, success=False)
        self.assertEqual(self.replay(before=[old], inline=[self.done], reads=1), 'passed')

    def test_b_fails_inline_despite_buffered_and_late_successes(self):
        late_a = replace(self.done, request='A')
        failure = replace(self.done, success=False)
        self.assertEqual(self.replay(before=[self.done], inline=[late_a, failure]), 'failed')

    def test_identical_text_from_other_operations_proves_nothing(self):
        for change in (dict(owner='page-1'), dict(request='A'), dict(request=None),
                       dict(source='sync'), dict(kind='progress')):
            with self.subTest(change=change):
                other = replace(self.done, **change)
                self.assertEqual(self.replay(other), 'blocked')
                self.assertEqual(self.replay(replace(other, success=False), self.done,
                                             reads=1), 'passed')

    def test_noise_does_not_extend_observation_budget(self):
        noise = replace(self.done, request='A', ms=4)
        self.assertEqual(self.replay(noise, replace(self.done, ms=5), reads=1), 'passed')
        self.assertEqual(self.replay(noise, replace(self.done, ms=6)), 'blocked')

    def test_first_terminal_failure_cannot_turn_green(self):
        failure = replace(self.done, success=False)
        self.assertEqual(self.replay(self.done, inline=[failure]), 'failed')

    def test_success_event_requires_independent_effect(self):
        self.assertEqual(self.replay(self.done, value='old', reads=1), 'failed')
        self.assertEqual(self.replay(self.done, value=None, reads=1), 'blocked')


class LifecycleTests(unittest.TestCase):
    # Stop A at either boundary, then deliver exactly one of these outcomes.
    late = ('grant', 'denial', 'permission error', 'location', 'location error')

    def pending(self, page, case):
        old = page.start()
        self.assertEqual(page.service_calls, [])
        if case in ('location', 'location error'):
            self.grant(page, old)
        self.assertFalse(old.outcome.done())
        return old

    def grant(self, page, request):
        calls = page.service_calls.copy()
        writes = page.writes.copy()
        request.permission.set_result(True)
        self.assertEqual(page.service_calls, [*calls, request])
        self.assertEqual(page.writes, writes)
        self.assertFalse(request.outcome.done())

    def finish_current(self, page, request, success=True):
        writes = page.writes.copy()
        calls = page.service_calls.copy()
        if success:
            expected = 'new'
            request.location.set_result(expected)
            self.assertEqual(request.outcome.result(timeout=0), 'new')
        else:
            expected = RuntimeError('801')
            request.location.set_exception(expected)
            self.assertIs(request.outcome.exception(timeout=0), expected)
        self.assertEqual(page.writes, [*writes, ('getCurrentLocation', expected),
                                       ('loading', False)])
        self.assertEqual(page.service_calls, calls)

    def settle_stale(self, page, old, case):
        self.assertFalse(old.outcome.done())
        writes = page.writes.copy()
        started = page.started.copy()
        calls = page.service_calls.copy()
        released = page.released.copy()
        if case == 'grant':
            old.permission.set_result(True)
            self.assertEqual(page.service_calls, calls)
            self.assertTrue(old.outcome.done())
            self.assertIsNone(old.outcome.result(timeout=0))
        elif case == 'denial':
            old.permission.set_result(False)
            self.assertIsInstance(old.outcome.exception(timeout=0), PermissionError)
        elif case == 'location':
            old.location.set_result('old')
            self.assertEqual(old.outcome.result(timeout=0), 'old')
        else:
            error = RuntimeError('permission failure' if case == 'permission error' else '801')
            stage = old.permission if case == 'permission error' else old.location
            stage.set_exception(error)
            self.assertIs(old.outcome.exception(timeout=0), error)
        self.assertEqual(page.started, started)
        self.assertEqual(page.service_calls, calls)
        self.assertEqual(page.writes, writes)
        self.assertEqual(page.released, [*released, old])

    def test_current_permission_denial_and_rejection_stop_before_service(self):
        for error in (None, RuntimeError('permission failure')):
            with self.subTest(error=error):
                page = LocationPage()
                request = page.start()
                if error is None:
                    request.permission.set_result(False)
                    failure = request.outcome.exception(timeout=0)
                    self.assertIsInstance(failure, PermissionError)
                else:
                    request.permission.set_exception(error)
                    failure = error
                    self.assertIs(request.outcome.exception(timeout=0), error)
                self.assertEqual(page.writes, [('loading', True), ('permission', failure),
                                               ('loading', False)])
                self.assertEqual(page.service_calls, [])
                self.assertEqual(page.released, [request])

    def test_hidden_destroyed_and_shown_again_without_a_new_action(self):
        for case, transition in product(self.late, ('hide', 'destroy', 'reenter')):
            with self.subTest(case=case, transition=transition):
                page = LocationPage()
                old = self.pending(page, case)
                if transition == 'destroy':
                    page.destroy()
                    page.show()
                else:
                    page.hide()
                    if transition == 'reenter':
                        page.show()
                self.assertEqual(page.started, [old])
                self.assertEqual(page.writes, [('loading', True), ('loading', False)])
                if transition != 'reenter':
                    with self.assertRaises(RuntimeError):
                        page.start()
                self.settle_stale(page, old, case)

    def start_pair(self, case, reenter):
        page = LocationPage()
        old = self.pending(page, case)
        calls = page.service_calls.copy()
        writes = [('loading', True)]
        if reenter:
            page.hide()
            page.show()
            writes.append(('loading', False))
        new = page.start()
        self.assertEqual(page.started, [old, new])
        self.assertEqual(page.service_calls, calls)
        self.assertEqual(page.writes, [*writes, ('loading', True)])
        self.assertEqual(page.released, [])
        return page, old, new

    def test_destroyed_page_cannot_affect_its_replacement(self):
        for case in self.late:
            with self.subTest(case=case):
                original = LocationPage()
                old = self.pending(original, case)
                original.destroy()
                replacement = LocationPage()
                new = replacement.start()
                self.settle_stale(original, old, case)
                self.assertEqual(replacement.writes, [('loading', True)])
                self.assertEqual(replacement.service_calls, [])
                self.assertEqual(replacement.released, [])
                self.assertFalse(new.outcome.done())
                self.grant(replacement, new)
                self.finish_current(replacement, new)
                self.assertEqual(replacement.released, [new])

    def test_a_settles_while_b_is_waiting_for_permission_or_location(self):
        for case, reenter, granted in product(self.late, (False, True), (False, True)):
            with self.subTest(case=case, reenter=reenter, granted=granted):
                page, old, new = self.start_pair(case, reenter)
                if granted:
                    self.grant(page, new)
                self.settle_stale(page, old, case)
                self.assertFalse(new.outcome.done())
                self.assertEqual(page.writes[-1], ('loading', True))
                if not granted:
                    self.grant(page, new)
                self.finish_current(page, new)
                self.assertEqual(page.released, [old, new])

    def test_b_success_or_error_survives_a_settling_last(self):
        for case, reenter, success in product(self.late, (False, True), (False, True)):
            with self.subTest(case=case, reenter=reenter, success=success):
                page, old, new = self.start_pair(case, reenter)
                self.grant(page, new)
                self.finish_current(page, new, success)
                self.assertEqual(page.released, [new])
                self.settle_stale(page, old, case)


if __name__ == '__main__':
    unittest.main()
