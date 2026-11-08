from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import unittest

from prototype.core import Incompatible, context_from_envelope, digest, freeze
from prototype.demo import ROOT, build_registry, load_inputs, render_record


class ExtensionTests(unittest.TestCase):
    def setUp(self):
        self.bindings, self.sources, self.envelopes = load_inputs()
        self.registry, self.entries = build_registry(True)
        self.metric = 'majordomo.max_nesting_depth'
        self.presenter = 'prototype.brace_depth_table'

    def context(self, envelope=None):
        return context_from_envelope(envelope or self.envelopes[0], self.bindings, self.sources)

    def synthetic_context(self, metrics):
        context = self.context()
        return replace(context, result=freeze({'metrics': metrics}))

    def test_fixture_depths_and_provisional_error(self):
        expected = {'a1': 1, 'a2': 3, 'b1': 1, 'invalid': 1}
        for envelope in self.envelopes:
            observation = self.registry.observe(self.metric, self.context(envelope))
            self.assertEqual(observation.value, expected[envelope['result']['fixture']])
            self.assertEqual(observation.provisional, envelope['state'] == 'error')
            self.assertEqual(observation.source_result_ref, digest(envelope['result']))

    def test_zero_missing_and_invalid_extension_values(self):
        for value, valid in ((0, True), (None, False), (-1, False), (True, False), ('2', False)):
            observation = self.registry.observe(self.metric, self.synthetic_context({'max_nesting_depth': value}))
            self.assertEqual(observation.value, value if valid else None)
            html = self.registry.render(self.metric, self.presenter, observation)
            self.assertIn('<td>0</td>' if valid else 'unavailable' if value is None else 'Invalid', html)
        missing = self.registry.observe(self.metric, self.synthetic_context({}))
        self.assertIn('unavailable', missing.missing_reason)

    def test_pending_does_not_invoke_extractor(self):
        from prototype.core import observe
        def forbidden(context):
            self.fail('Pending state called extractor')
        metric = replace(self.registry.metrics[self.metric], extract=forbidden)
        for state in ('waiting', 'processing'):
            observation = observe(metric, self.context({**self.envelopes[0], 'state': state}))
            self.assertIsNone(observation.value)
            self.assertNotIn('<table>', self.registry.render(self.metric, self.presenter, observation))

    def test_presenter_dispatch_compatibility(self):
        observation = self.registry.observe(self.metric, self.context())
        with self.assertRaises(Incompatible):
            self.registry.render(self.metric, 'prototype.scalar', observation)
        self.assertIn('Source brace-depth observation', self.registry.render(self.metric, self.presenter, observation))

    def test_binding_and_attempt_separation(self):
        contexts = {e['binding_key']: self.context(e) for e in self.envelopes}
        self.assertEqual(contexts['a1_main'].source_result_ref, contexts['a1_other'].source_result_ref)
        self.assertNotEqual(dict(contexts['a1_main'].identity), dict(contexts['a1_other'].identity))
        self.assertNotEqual(contexts['a1_main'].envelope_ref, contexts['a1_other'].envelope_ref)
        self.assertEqual(contexts['a1_main'].identity['user_id'], contexts['a2_main'].identity['user_id'])
        self.assertNotEqual(contexts['a1_main'].identity['attempt_number'], contexts['a2_main'].identity['attempt_number'])
        self.assertNotEqual(contexts['a1_main'].source_result_ref, contexts['a2_main'].source_result_ref)

    def test_baseline_card_unchanged_with_extension(self):
        baseline, entries = build_registry(False)
        for envelope in self.envelopes:
            context = self.context(envelope)
            before = baseline.render(entries[0][1], entries[0][2], baseline.observe(entries[0][1], context))
            after = self.registry.render(entries[0][1], entries[0][2], self.registry.observe(entries[0][1], context))
            self.assertEqual(before, after)

    def test_extension_does_not_mutate_rules_or_inputs(self):
        before = deepcopy((self.bindings, self.sources, self.envelopes))
        for envelope in self.envelopes:
            render_record(envelope['binding_key'], self.context(envelope), self.registry, self.entries)
        self.assertEqual(before, (self.bindings, self.sources, self.envelopes))

    def test_extension_presenter_escapes_missing_reason(self):
        observation = replace(self.registry.observe(self.metric, self.context()), value=None,
                              missing_reason='<script>bad()</script>')
        html = self.registry.render(self.metric, self.presenter, observation)
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('<script>', html)

    def test_error_cannot_be_promoted(self):
        envelope = next(e for e in self.envelopes if e['state'] == 'error')
        with self.assertRaises(Incompatible):
            self.context({**envelope, 'state': 'available'})


if __name__ == '__main__':
    unittest.main()
