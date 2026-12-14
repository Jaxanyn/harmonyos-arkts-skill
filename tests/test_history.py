"""Exercise record reuse with hand-authored fixtures. No project reports are read."""
from dataclasses import replace
import unittest

if __package__:
    from .history_examples import Attempt, Check, Citation, Review, counts, review
else:
    from history_examples import Attempt, Check, Citation, Review, counts, review


VISIBLE = Check(project='sample', case='late-grant', contract='visible-only',
                expected='zero calls', source='rev1+edit1', test='grant-v1',
                fixture='permissions-v1', target='entry/debug', environment='host/mock',
                inputs='start-hide-grant', state='offline/empty-cache')
PASS = Attempt('run-2', 20, VISIBLE, 'passed', 1, 1, 0, 'zero calls', 'trace-2')
PROOF = Citation('run-2', 20, 'trace-2')
FAIL = Attempt('run-1', 10, VISIBLE, 'failed', 1, 1, 1, 'one call', 'trace-1',
               trigger='grant arrives after hide')


class TestHistory(unittest.TestCase):
    def inspect(self, *attempts, check=VISIBLE, verified=None, **options):
        return review(check, attempts, verified={(VISIBLE, PROOF)} if verified is None else verified,
                      fresh=options.pop('fresh', True), **options)

    def test_matching_pass_has_one_original_citation_even_with_duplicate_reports(self):
        self.assertEqual(self.inspect(PASS, PASS),
                         Review((), PROOF, 'matching evidence'))

    def test_separate_new_executions_from_reuse_and_never_mask_a_new_failure(self):
        reviewed = {VISIBLE: self.inspect(PASS, PASS)}
        self.assertEqual(counts([], reviewed), (0, 1))
        new_failure = replace(FAIL, run='run-3', time=30)
        self.assertEqual(counts([new_failure, new_failure], reviewed), (1, 0))
        blocked = replace(new_failure, result='blocked', executed=0, exit_code=None)
        self.assertEqual(counts([blocked], reviewed), (0, 0))

    def test_changed_conditions_require_targeted_verification(self):
        changes = dict(project='other', case='different', contract='background',
                       expected='one call', source='rev1+edit2', test='grant-v2',
                       fixture='permissions-v2', target='library/release',
                       environment='device/api12', inputs='start-grant-hide',
                       state='online/empty-cache')
        for key, value in changes.items():
            with self.subTest(field=key):
                requested = replace(VISIBLE, **{key: value})
                self.assertEqual(self.inspect(PASS, check=requested),
                                 Review((), None, 'no matching conditions'))

    def test_matching_unknown_conditions_cannot_validate_each_other(self):
        for unknown in (dict(source=''), dict(state=' '), dict(environment='')):
            with self.subTest(unknown=unknown):
                check = replace(VISIBLE, **unknown)
                self.assertEqual(self.inspect(replace(PASS, check=check), check=check),
                                 Review((), None, 'incomplete conditions'))

    def test_template_skips_and_contradictory_counts_do_not_pass(self):
        for invalid in (dict(selected=0, executed=0), dict(executed=0), dict(executed=2),
                        dict(selected=0), dict(exit_code=1), dict(exit_code=None),
                        dict(actual='one call'), dict(actual=None), dict(evidence=''),
                        dict(result='blocked'), dict(result='not-run'),
                        dict(result='not-applicable')):
            with self.subTest(invalid=invalid):
                self.assertEqual(self.inspect(replace(PASS, **invalid)),
                                 Review((), None, 'unverified assertion'))

    def test_evidence_must_be_verified_for_the_original_run(self):
        for verified in (set(), {(VISIBLE, replace(PROOF, run='run-3'))},
                         {(VISIBLE, replace(PROOF, time=30))}):
            with self.subTest(verified=verified):
                self.assertIsNone(self.inspect(PASS, verified=verified).reused)
        for missing in (dict(run=''), dict(time=0)):
            with self.subTest(missing=missing):
                self.assertEqual(self.inspect(replace(PASS, **missing)).reason,
                                 'missing provenance')

    def test_one_trace_cannot_certify_another_assertion_or_revision(self):
        for check in (replace(VISIBLE, case='other'), replace(VISIBLE, source='rev1+edit2')):
            with self.subTest(check=check):
                self.assertIsNone(self.inspect(replace(PASS, check=check), check=check).reused)

    def test_no_history_and_stale_or_explicitly_excluded_work(self):
        self.assertEqual(self.inspect(), Review((), None, 'no matching conditions'))
        self.assertEqual(self.inspect(PASS, fresh=False).reason, 'fresh observation required')
        self.assertEqual(self.inspect(PASS, rerun=True).reason, 'fresh observation required')
        self.assertEqual(self.inspect(FAIL, PASS, excluded=True), Review((), None, 'excluded'))

    def test_never_fall_back_to_an_older_green_report(self):
        for latest in (replace(FAIL, time=30), replace(PASS, run='run-3', time=30,
                                                      result='blocked', executed=0)):
            for records in ((latest, PASS), (PASS, latest)):
                with self.subTest(latest=latest.result, first=records[0].run):
                    self.assertIsNone(self.inspect(*records).reused)

    def test_a_retry_alone_cannot_erase_an_intermittent_failure(self):
        self.assertEqual(self.inspect(FAIL, FAIL, PASS),
                         Review(('run-1',), None, 'unresolved failure'))

    def test_ambiguous_order_or_run_identity_is_not_resolved_by_file_order(self):
        for conflict in (replace(PASS, run='run-3'), replace(PASS, time=10)):
            with self.subTest(conflict=conflict):
                self.assertEqual(self.inspect(conflict, PASS),
                                 Review((), None, 'ambiguous attempts'))

    def test_older_trigger_helps_after_a_fix_without_certifying_the_fix(self):
        fixed = replace(VISIBLE, source='rev1+edit2')
        history = [FAIL]
        self.assertEqual(self.inspect(*history, check=fixed),
                         Review(('run-1',), None, 'no matching conditions'))
        history.append(replace(PASS, check=fixed, retest_of='run-1'))
        self.assertEqual(self.inspect(*history, check=fixed, verified={(fixed, PROOF)}),
                         Review(('run-1',), PROOF, 'matching evidence'))
        self.assertEqual(history[1].retest_of, history[0].run)
        self.assertEqual(history[0].actual, 'one call')

    def test_untraceable_retest_must_not_hide_a_gap(self):
        retest = replace(PASS, retest_of='run-1')
        prior = replace(FAIL, check=replace(VISIBLE, source='older'))
        for history in ((), (replace(prior, time=30),), (replace(prior, run='run-4'),)):
            with self.subTest(history=history):
                self.assertEqual(self.inspect(retest, *history).reason, 'unlinked retest')

    def test_do_not_import_lessons_across_projects_contracts_or_triggers(self):
        for different in (dict(project='other'), dict(contract='background'),
                          dict(case='page-open'), dict(inputs='start-grant-hide'),
                          dict(state='online/empty-cache')):
            with self.subTest(different=different):
                other = replace(FAIL, check=replace(VISIBLE, **different))
                self.assertEqual(self.inspect(other, PASS), Review((), PROOF, 'matching evidence'))

    def test_refresh_only_affected_case_and_keep_raw_details_local(self):
        changed = replace(VISIBLE, source='rev1+edit2')
        other = replace(VISIBLE, case='parse', contract='byte-order', expected='258',
                        test='parser', fixture='bytes', inputs='01 02', state='stateless')
        parser = replace(PASS, check=other, actual='258', evidence='trace-3')
        proof = Citation('run-2', 20, 'trace-3')
        private = replace(FAIL, trigger='PRIVATE_DIAGNOSTIC', actual='PRIVATE_VALUE')
        history = (private, PASS, parser)
        decisions = [self.inspect(*history, check=item, verified={(other, proof), (VISIBLE, PROOF)})
                     for item in (changed, other)]
        self.assertEqual([d.reused for d in decisions], [None, proof])
        self.assertEqual(decisions[0].lessons, ('run-1',))
        self.assertNotIn('PRIVATE_', repr(decisions))
        retest = replace(PASS, run='run-3', check=changed, time=30, retest_of='run-1')
        self.assertEqual(counts([retest], dict(zip((changed, other), decisions))), (1, 1))

    def test_private_paths_or_raw_run_names_cannot_be_shared_as_citations(self):
        for raw in (dict(run='PRIVATE_OPERATOR'), dict(evidence='PRIVATE_PATH/report.log')):
            with self.subTest(raw=raw):
                proof = replace(PROOF, **raw)
                result = self.inspect(replace(PASS, **raw), verified={(VISIBLE, proof)})
                self.assertIsNone(result.reused)
                self.assertNotIn('PRIVATE_', repr(result))
        self.assertEqual(self.inspect(replace(FAIL, run='PRIVATE_OPERATOR')).lessons, ())


if __name__ == '__main__':
    unittest.main()
