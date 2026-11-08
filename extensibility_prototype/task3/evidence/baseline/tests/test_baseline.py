from copy import deepcopy
from dataclasses import replace
import unittest

from prototype.baseline import register
from prototype.core import Incompatible, Registry, context_from_envelope, digest
from prototype.demo import load_inputs, render_record


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.bindings, self.sources, self.envelopes = load_inputs()
        self.registry = Registry()
        register(self.registry)

    def context(self, envelope=None):
        return context_from_envelope(envelope or self.envelopes[0], self.bindings, self.sources)

    def test_known_values_and_association(self):
        for envelope in self.envelopes:
            with self.subTest(binding=envelope['binding_key']):
                context = self.context(envelope)
                observation = self.registry.observe('majordomo.code_lines', context)
                self.assertEqual(observation.value, envelope['result']['metrics']['code_lines'])
                self.assertEqual(dict(observation.identity), envelope['identity'])
                self.assertEqual(observation.content_hash, envelope['result']['content_hash'])
                self.assertEqual(observation.source_result_ref, digest(envelope['result']))

    def test_pending_hides_value(self):
        for state in ('waiting', 'processing'):
            observation = self.registry.observe('majordomo.code_lines', self.context({**self.envelopes[0], 'state': state}))
            self.assertIsNone(observation.value)
            self.assertTrue(observation.missing_reason)

    def test_error_is_provisional(self):
        envelope = next(item for item in self.envelopes if item['state'] == 'error')
        self.assertTrue(self.registry.observe('majordomo.code_lines', self.context(envelope)).provisional)

    def test_zero_and_missing_are_distinct(self):
        metric = self.registry.metrics['majordomo.code_lines']
        from prototype.core import observe
        self.assertEqual(observe(replace(metric, extract=lambda c: 0), self.context()).value, 0)
        missing = observe(replace(metric, extract=lambda c: None), self.context())
        self.assertIsNone(missing.value)
        self.assertTrue(missing.missing_reason)

    def test_invalid_numeric_values(self):
        from prototype.core import observe
        metric = self.registry.metrics['majordomo.code_lines']
        for value in (-1, True, '3', 3.5):
            observation = observe(replace(metric, extract=lambda c, v=value: v), self.context())
            self.assertIsNone(observation.value)
            self.assertIn('Invalid', observation.missing_reason)

    def test_duplicate_registrations_rejected(self):
        with self.assertRaises(Incompatible):
            register(self.registry)
        with self.assertRaises(Incompatible):
            self.registry.register_presentation(self.registry.presentations['prototype.scalar'])

    def test_versions_rejected(self):
        with self.assertRaises(Incompatible):
            self.context({**self.envelopes[0], 'schema_version': 2})
        with self.assertRaises(Incompatible):
            self.registry.register_metric(replace(self.registry.metrics['majordomo.code_lines'], identifier='new', input_contract_version=2))

    def test_incompatible_presenter(self):
        presenter = self.registry.presentations['prototype.scalar']
        with self.assertRaises(Incompatible):
            self.registry.register_presentation(replace(presenter, identifier='new', metric_ids=('unknown',)))
        from prototype.core import render_card
        metric = self.registry.metrics['majordomo.code_lines']
        with self.assertRaises(Incompatible):
            render_card(metric, self.registry.observe(metric.identifier, self.context()), replace(presenter, metric_ids=('other',)))

    def test_source_mutation_rejected(self):
        for field in ('identity', 'result'):
            envelope = deepcopy(self.envelopes[0])
            if field == 'identity':
                envelope[field]['attempt_number'] += 1
            else:
                envelope[field]['rules'][next(iter(envelope[field]['rules']))] = 'tampered'
            with self.assertRaises(Incompatible):
                self.context(envelope)

    def test_inputs_immutable(self):
        before = deepcopy(self.envelopes)
        context = self.context()
        with self.assertRaises(TypeError):
            context.result['metrics']['code_lines'] = 999
        render_record('baseline', context, self.registry, [('prototype.baseline', 'majordomo.code_lines', 'prototype.scalar')])
        self.assertEqual(before, self.envelopes)

    def test_extension_failure_is_explicit(self):
        from prototype.core import observe, render_card
        def broken(*args):
            raise RuntimeError('private details must not leak')
        metric = self.registry.metrics['majordomo.code_lines']
        observation = observe(replace(metric, extract=broken), self.context())
        self.assertIsNone(observation.value)
        self.assertIn('RuntimeError', observation.missing_reason)
        html = render_card(metric, observation, replace(self.registry.presentations['prototype.scalar'], render=broken))
        self.assertIn('Presentation unavailable', html)
        self.assertNotIn('private details', html)

    def test_data_escaping(self):
        from prototype.core import render_card
        metric = replace(self.registry.metrics['majordomo.code_lines'], label='<script>alert(1)</script>', provenance='<img onerror=x>')
        observation = self.registry.observe(metric.identifier, self.context())
        html = render_card(metric, observation, self.registry.presentations['prototype.scalar'])
        self.assertIn('&lt;script&gt;', html)
        self.assertNotIn('<script>', html)
        self.assertNotIn('<img', html)
        rendered, _ = render_record('<script>', self.context(), self.registry, [('prototype.baseline', metric.identifier, 'prototype.scalar')])
        self.assertNotIn('<script>', rendered)


if __name__ == '__main__':
    unittest.main()
