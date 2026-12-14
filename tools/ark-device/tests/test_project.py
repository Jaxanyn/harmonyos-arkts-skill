import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ark_device.project import main, load_plan, build, default_evidence_directory, inspect_project
from ark_device.hdc import DeviceError
from ark_device.process import CommandCancelled


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / 'build-profile.json5').write_text('{}')
        self.hap = self.root / 'app.hap'
        with zipfile.ZipFile(self.hap, 'w') as z:
            z.writestr('module.json', json.dumps({'app': {'bundleName': 'com.example.app'},
                        'module': {'name': 'entry', 'abilities': [{'name': 'EntryAbility'}]}}))
        self.plan = {'project': str(self.root), 'argv': [sys.executable, '-c', "print('build succeeded')"],
                     'hap': 'app.hap', 'bundle': 'com.example.app', 'module': 'entry',
                     'ability': 'EntryAbility', 'product': 'default', 'target': 'default', 'build_mode': 'debug'}
        self.file = self.root / 'plan.json'
        self.out = self.root / 'output'

    def write(self):
        self.file.write_text(json.dumps(self.plan))

    def test_invalid_acceptance_prevents_preparation_build_and_device_access(self):
        self.write()
        config = self.root / 'acceptance.json'
        for option, source, value in [
            ('--plan', self.file, '{"required_log_patterns": ["["]}'),
            ('--project', self.root, '{"require_stable_process": false}'),
        ]:
            config.write_text(value)
            with self.subTest(option=option), patch('ark_device.planning.prepare') as prepare, \
                    patch('ark_device.project.Hdc') as adapter, patch('ark_device.project.build') as build_mock, \
                    patch('ark_device.project.capture_session') as capture, \
                    contextlib.redirect_stdout(io.StringIO()) as output:
                prepare.side_effect = AssertionError('project prepared before validating acceptance')
                adapter.side_effect = AssertionError('HDC called before validating acceptance')
                code = main(['run', option, str(source), '--acceptance', str(config),
                             '--output', str(self.root / option)])
                self.assertEqual(code, 1)
                report = json.loads(output.getvalue())
                self.assertEqual(report['error']['code'], 'INVALID_ACCEPTANCE_CONFIG')
                self.assertEqual(report['business_acceptance'], 'not-run')
                prepare.assert_not_called()
                adapter.assert_not_called()
                build_mock.assert_not_called()
                capture.assert_not_called()

    def test_project_run_keeps_preflight_rules_when_file_changes(self):
        self.write()
        config = self.root / 'acceptance.json'
        config.write_text('{"forbidden_log_patterns": ["crash"]}', encoding='utf-8-sig')

        def collect(hdc, bundle, seconds, limit, directory, result, launch, **kwargs):
            config.unlink()
            log = directory / 'target.log'
            log.write_text('ready')
            result['logs'] = {'status': 'passed', 'lines': 1, 'truncated': False,
                              'device_dropped_lines_observed': 0, 'path': str(log)}

        with patch('ark_device.project.Hdc') as adapter, patch('ark_device.project.build', return_value={}), \
                patch('ark_device.project.capture_session', side_effect=collect), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            adapter.return_value.evidence = []
            adapter.return_value.device = 'synthetic'
            adapter.return_value.install.return_value = {'status': 'passed'}
            code = main(['run', '--plan', str(self.file), '--acceptance', str(config), '--output', str(self.out)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(output.getvalue())['business_acceptance'], 'passed')
        self.assertFalse(config.exists())

    def test_failed_build_does_not_install_existing_hap(self):
        self.plan['argv'] = [sys.executable, '-c', "print('compiler error');raise SystemExit(1)"]
        self.write()
        with patch('ark_device.project.Hdc') as adapter, patch('ark_device.project.save_report', return_value='{}'), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['run', '--plan', str(self.file), '--output', str(self.out)]), 1)
            adapter.return_value.install.assert_not_called()
            adapter.return_value.launch.assert_not_called()
        self.assertIn('compiler error', (self.out / 'build.log').read_text())

    def test_cancelled_build_retains_output_and_never_installs(self):
        self.write()
        evidence = {'argv': self.plan['argv'], 'output': 'compile started', 'exit_code': -1,
                    'timed_out': False, 'truncated': False, 'duration_seconds': .1}
        with patch('ark_device.project.Hdc') as adapter, \
                patch('ark_device.project.execute', side_effect=CommandCancelled(evidence)), \
                patch('ark_device.project.save_report', return_value='{}') as save, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(['run', '--plan', str(self.file), '--output', str(self.out)]), 130)
            adapter.return_value.install.assert_not_called()
            self.assertEqual(save.call_args.args[1]['build']['status'], 'cancelled')
        self.assertEqual((self.out / 'build.log').read_text(), 'compile started')

    def test_hap_must_stay_in_project(self):
        self.plan['hap'] = '../other.hap'
        self.write()
        with self.assertRaises(ValueError):
            load_plan(self.file)

    def test_success_records_reused_artifact_and_freezes_copy(self):
        self.out.mkdir()
        result = {}
        package = build(self.plan, self.root, self.hap, self.out, 5, result)
        self.assertFalse(result['build']['artifact_changed'])
        self.hap.write_bytes(b'changed after build')
        self.assertTrue(zipfile.is_zipfile(package['path']))

    def test_build_runs_in_project_with_process_scoped_java(self):
        self.out.mkdir()
        self.plan['env'] = {'JAVA_HOME': str(self.root / 'java')}
        self.plan['argv'] = [sys.executable, '-c', 'import os; print(os.getcwd()); print(os.environ["PATH"].split(os.pathsep)[0])']
        build(self.plan, self.root, self.hap, self.out, 5, {})
        output = (self.out / 'build.log').read_text()
        self.assertIn(str(self.root), output)
        self.assertIn(str(self.root / 'java' / 'bin'), output)

    def test_wrong_target_blocks_before_install(self):
        self.out.mkdir()
        self.plan['bundle'] = 'com.other.app'
        with self.assertRaises(DeviceError) as caught:
            build(self.plan, self.root, self.hap, self.out, 5, {})
        self.assertEqual(caught.exception.code, 'TARGET_MISMATCH')

    def test_timeout_cannot_accept_old_hap(self):
        self.out.mkdir()
        self.plan['argv'] = [sys.executable, '-c', 'import time; time.sleep(10)']
        with self.assertRaises(DeviceError) as caught:
            build(self.plan, self.root, self.hap, self.out, .1, {})
        self.assertEqual(caught.exception.code, 'BUILD_FAILED')

    def test_inspect_ignores_dependencies_and_outputs(self):
        for folder in ('entry/src/main', 'oh_modules/example', 'entry/build/tmp'):
            p = self.root / folder
            p.mkdir(parents=True)
            (p / 'module.json5').write_text('{}')
        self.assertEqual(len(inspect_project(self.root)['module_candidates']), 1)

    def test_default_evidence_stays_on_the_project_volume(self):
        expected = self.root.parent / '.ark-evidence' / 'ark-project-unit'
        with patch.object(Path, 'mkdir'), patch('ark_device.project.tempfile.mkdtemp', return_value=str(expected)) as mkdtemp:
            directory = default_evidence_directory(self.root)
        self.assertEqual(directory, expected)
        mkdtemp.assert_called_once_with(prefix='ark-project-', dir=self.root.parent / '.ark-evidence')

    def test_no_device_prevents_build(self):
        self.write()
        with patch('ark_device.project.Hdc') as adapter, patch('ark_device.project.build') as builder, patch('ark_device.project.save_report', return_value='{}'), contextlib.redirect_stdout(io.StringIO()):
            adapter.return_value.select.side_effect = DeviceError('NO_DEVICE', 'not connected')
            self.assertEqual(main(['run', '--plan', str(self.file), '--output', str(self.out)]), 1)
            builder.assert_not_called()

    def test_plan_without_output_uses_its_project_volume(self):
        self.write()
        with patch('ark_device.project.Hdc') as adapter, \
                patch('ark_device.project.default_evidence_directory', return_value=self.out) as evidence, \
                patch('ark_device.project.save_report', return_value='{}'), contextlib.redirect_stdout(io.StringIO()):
            adapter.return_value.select.side_effect = DeviceError('NO_DEVICE', 'not connected')
            self.assertEqual(main(['run', '--plan', str(self.file)]), 1)
        evidence.assert_called_once_with(self.root)


if __name__ == '__main__':
    unittest.main()
