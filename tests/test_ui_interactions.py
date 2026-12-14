"""Replay hand-authored UI observations. No SDK, wall clock or device is involved."""
from dataclasses import replace
import unittest
from unittest.mock import Mock

if __package__:
    from .ui_interaction_examples import View, check_choice, check_edit
else:
    from ui_interaction_examples import View, check_choice, check_edit


class SelectionTests(unittest.TestCase):
    # The menu is open. The option text is already present before the action.
    before = View(0, 'row-1', 'A', menu_open=True, options=('A', 'B'))
    chosen = View(2, 'row-1', 'B')
    refreshed = View(4, 'row-1', 'B', revision=1)

    def replay(self, *frames, before=None, dispatch=True):
        choose = Mock(return_value=iter(frames))
        result = check_choice(self.before if before is None else before, choose,
                              owner='row-1', initial='A', expected='B', deadline_ms=5)
        if dispatch:
            choose.assert_called_once_with('B')
        else:
            choose.assert_not_called()
        return result

    def test_one_action_then_fresh_value_and_refresh(self):
        pending = View(1, 'row-1', 'A', menu_open=True, options=('A', 'B'), settled=False)
        self.assertEqual(self.replay(pending, self.chosen, self.refreshed), ('passed', 'passed'))

    def test_wrong_baseline_or_unresolved_target_prevents_dispatch(self):
        for change in [{'value': 'B'}, {'owner': 'row-2'}, {'menu_open': False},
                       {'options': ('A',)}, {'options': ('B', 'B')},
                       {'actionable': False}, {'settled': False}, {'ms': 5}]:
            with self.subTest(change=change):
                before = replace(self.before, **change)
                self.assertEqual(self.replay(self.chosen, self.refreshed, before=before, dispatch=False),
                                 ('blocked', 'blocked'))

    def test_option_label_in_open_menu_is_not_a_selection(self):
        for value in ('A', 'B'):
            with self.subTest(value=value):
                open_menu = replace(self.before, ms=2, value=value)
                self.assertEqual(self.replay(open_menu), ('failed', 'blocked'))

    def test_closed_menu_with_unchanged_value_fails_even_if_later_corrected(self):
        unchanged = replace(self.chosen, value='A')
        self.assertEqual(self.replay(unchanged, self.refreshed), ('failed', 'blocked'))

    def test_wrong_owner_or_unreadable_value_cannot_prove_selection(self):
        for frame in (replace(self.chosen, owner='row-2'), replace(self.chosen, value=None)):
            with self.subTest(frame=frame):
                self.assertEqual(self.replay(frame), ('blocked', 'blocked'))

    def test_no_completion_or_late_success_never_replays_action(self):
        for frames in [(), (replace(self.chosen, settled=False),), (replace(self.chosen, ms=6),),
                       (replace(self.chosen, ms=0),), (replace(self.chosen, revision=-1),)]:
            with self.subTest(frames=frames):
                self.assertEqual(self.replay(*frames), ('blocked', 'blocked'))

    def test_retention_requires_a_new_refresh_on_the_same_control(self):
        for frame in [replace(self.refreshed, revision=0), replace(self.refreshed, owner='row-2'),
                      replace(self.refreshed, settled=False), replace(self.refreshed, ms=6)]:
            with self.subTest(frame=frame):
                self.assertEqual(self.replay(self.chosen, frame), ('passed', 'blocked'))

    def test_refresh_loses_choice_and_no_reselection_masks_it(self):
        lost = replace(self.refreshed, value='A')
        self.assertEqual(self.replay(self.chosen, lost, replace(self.refreshed, ms=5)),
                         ('passed', 'failed'))

    def test_first_completed_refresh_at_deadline_counts(self):
        self.assertEqual(self.replay(self.chosen, replace(self.refreshed, ms=5)), ('passed', 'passed'))

    def test_later_refresh_cannot_replace_missing_first_refresh_evidence(self):
        unreadable = replace(self.refreshed, value=None)
        later = replace(self.refreshed, ms=5, revision=2)
        for frames in [(unreadable, later), (later,)]:
            with self.subTest(frames=frames):
                self.assertEqual(self.replay(self.chosen, *frames), ('passed', 'blocked'))

    def test_missing_pre_refresh_read_cannot_establish_the_transition(self):
        later = replace(self.refreshed, ms=5, revision=2)
        self.assertEqual(self.replay(self.refreshed, later), ('blocked', 'blocked'))


class EditTests(unittest.TestCase):
    original = View(0, 'item', 'old')
    draft = View(1, 'item', 'new')
    reopened = View(3, 'item', 'new')

    def test_unconfirmed_or_appended_input_stops_before_save(self):
        for draft in [replace(self.draft, value='oldnew'), replace(self.draft, value=None),
                      replace(self.draft, owner='other'), replace(self.draft, value='old')]:
            with self.subTest(draft=draft):
                save = Mock(return_value=self.reopened)
                self.assertEqual(check_edit(self.original, draft, save, intended='new',
                                            expected='new', deadline_ms=5), 'blocked')
                save.assert_not_called()

    def test_save_requires_the_reopened_record_to_show_the_new_value(self):
        for change, verdict in [({}, 'passed'), ({'value': 'old'}, 'failed'),
                                ({'owner': 'other'}, 'blocked'), ({'settled': False}, 'blocked'),
                                ({'ms': 6}, 'blocked')]:
            with self.subTest(change=change):
                save = Mock(return_value=replace(self.reopened, **change))
                self.assertEqual(check_edit(self.original, self.draft, save, intended='new',
                                            expected='new', deadline_ms=5), verdict)
                save.assert_called_once_with()

    def test_cancel_requires_a_changed_draft_and_preserves_original(self):
        for value, verdict in [('old', 'passed'), ('new', 'failed')]:
            with self.subTest(value=value):
                cancel = Mock(return_value=replace(self.reopened, value=value))
                self.assertEqual(check_edit(self.original, self.draft, cancel, intended='new',
                                            expected='old', deadline_ms=5), verdict)
                cancel.assert_called_once_with()
        untouched = replace(self.draft, value='old')
        cancel = Mock(return_value=replace(self.reopened, value='old'))
        self.assertEqual(check_edit(self.original, untouched, cancel, intended='old',
                                    expected='old', deadline_ms=5), 'blocked')
        cancel.assert_not_called()


if __name__ == '__main__':
    unittest.main()
