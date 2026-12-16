"""Negative cases that must be rejected before any Moodle write."""
from copy import deepcopy
import json
import unittest

from connector import ROOT, Rejected, make_envelope, render_feedback, validate, flatten, digest, publish


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.result = json.loads((ROOT / 'evidence/analysis/a1.majordomo.json').read_text())
        self.identity = {"course_id": 2, "course_module_id": 2, "assignment_id": 1, "user_id": 3,
                         "submission_id": 1, "attempt_number": 0, "modified_at": 123}
        self.manifest = {"bindings": {"test": {"fixture": "a1", "content_hash": self.result["content_hash"], "identity": self.identity}}}
        self.envelope = make_envelope(self.manifest, "test", "available")

    def test_retry_reads_only_this_runtime_and_preserves_previous_report(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import connector
        import extended_experiment as experiment

        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / 'experiments/moodle-comments'
            runtime = site / 'runtime'
            runtime.mkdir(parents=True)
            (runtime / 'manifest.json').write_text('{}')
            (runtime / 'tokens.json').write_text('{"connector":"synthetic"}')
            latest = runtime / 'last-extended-results.json'
            with (patch('builtins.print'), patch.object(connector, 'ROOT', site), patch.object(experiment, 'ROOT', site),
                  patch.object(experiment.sys, 'argv', ['experiment', '--retry-failed']),
                  patch.object(experiment, 'php_state', return_value={}) as snapshot):
                connector.run_dir.cache_clear()
                self.addCleanup(connector.run_dir.cache_clear)
                with self.assertRaisesRegex(SystemExit, 'No prior report'):
                    experiment.main()
                previous = connector.run_dir() / 'extended-results.json'
                data = json.dumps({'cases': [{'case': 'final_database_snapshot', 'outcome': 'fail'}]})
                previous.write_text(data)
                latest.write_text(data)
                connector.run_dir.cache_clear()
                self.assertFalse(experiment.main())
                snapshot.assert_called_once_with('snapshot', 'final')
                current = connector.run_dir() / 'extended-results.json'
                self.assertEqual(json.loads(current.read_text())['passed'], 1)
                self.assertEqual(current.read_bytes(), latest.read_bytes())
                self.assertEqual(previous.read_text(), data)

    def test_genuine_result_is_accepted(self):
        validate(self.envelope, self.manifest)

    def test_wrong_user_assignment_attempt_and_revision_are_rejected(self):
        for field in self.identity:
            with self.subTest(field=field):
                changed = deepcopy(self.envelope)
                changed["identity"][field] += 1
                with self.assertRaises(Rejected):
                    validate(changed, self.manifest)

    def test_tampered_outcome_or_metric_is_rejected(self):
        for key in ("rules", "metrics"):
            changed = deepcopy(self.envelope)
            first = next(iter(changed["result"][key]))
            changed["result"][key][first] = "tampered"
            with self.assertRaises(Rejected):
                validate(changed, self.manifest)

    def test_unsupported_contract_or_processing_state_is_rejected(self):
        for field, value in (("schema_version", 2), ("state", "all-passed")):
            changed = deepcopy(self.envelope)
            changed[field] = value
            with self.assertRaises(Rejected):
                validate(changed, self.manifest)

    def test_real_parse_error_cannot_be_claimed_available(self):
        bad = json.loads((ROOT / 'evidence/analysis/invalid.majordomo.json').read_text())
        manifest = {"bindings": {"invalid": {"fixture": "invalid", "content_hash": bad["content_hash"], "identity": self.identity}}}
        with self.assertRaises(Rejected):
            validate(make_envelope(manifest, "invalid", "available"), manifest)
        envelope = make_envelope(manifest, "invalid", "error")
        validate(envelope, manifest)
        html, _ = render_feedback(envelope)
        self.assertIn("255", html)
        self.assertIn("provisional", html)
        self.assertIn("N/A means not assessed", html)

    def test_waiting_processing_and_error_do_not_claim_pass_or_fail(self):
        for state in ("waiting", "processing"):
            envelope = make_envelope(self.manifest, "test", state)
            html, _ = render_feedback(envelope)
            self.assertNotIn("<table>", html)
            self.assertNotIn("Source code metrics", html)

    def test_rule_guidance_is_escaped(self):
        changed = deepcopy(self.envelope)
        rules = next(group for group in changed['result']['student_display']['topic_results'].values() if group)
        rules[0]['feedback'] = '<script>alert("x")</script>'
        html, _ = render_feedback(changed)
        self.assertNotIn('<script>', html)
        self.assertIn('&lt;script&gt;', html)

    def test_record_reference_separates_attempts_and_processing_states(self):
        initial = digest(self.envelope)
        changed = deepcopy(self.envelope)
        changed['identity']['attempt_number'] = 1
        self.assertNotEqual(initial, digest(changed))
        changed = deepcopy(self.envelope)
        changed['state'] = 'processing'
        self.assertNotEqual(initial, digest(changed))

    def test_nested_moodle_arguments_preserve_false_and_explicit_zero_attempt(self):
        fields = dict(flatten({'attemptnumber': 0, 'addattempt': False, 'plugindata': {'editor': {'format': 1, 'text': 'a&b'}}}))
        self.assertEqual(fields['attemptnumber'], 0)
        self.assertEqual(fields['addattempt'], 0)
        self.assertEqual(fields['plugindata[editor][text]'], 'a&b')

    def test_graded_assignment_is_rejected_before_a_write(self):
        calls = []
        identity = self.identity
        class GradedAssignment:
            def call(self, function, **fields):
                calls.append(function)
                if function != 'mod_assign_get_assignments':
                    raise AssertionError('No further request should be sent for a graded assignment')
                return {'courses': [{'assignments': [{'id': identity['assignment_id'], 'cmid': identity['course_module_id'], 'grade': 100}]}]}
        with self.assertRaisesRegex(Rejected, 'numeric grading'):
            publish(GradedAssignment(), self.envelope, self.manifest)
        self.assertEqual(calls, ['mod_assign_get_assignments'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
