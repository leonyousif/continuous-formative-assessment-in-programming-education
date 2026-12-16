"""Expose an existing source metric through the Task 3 extension interface.

No calculator, aggregation, rule judgement or Moodle transport is added here.
"""
from html import escape

from ..core import MetricDefinition, PresentationDefinition, value_text


def extract(context):
    return context.result.get('metrics', {}).get('max_nesting_depth')


def render_depth(metric, observation):
    if observation.value is None:
        return f'<p>{escape(value_text(observation))}</p>'
    return ('<table><caption>Source brace-depth observation</caption>'
            '<thead><tr><th>Value</th><th>Meaning</th></tr></thead><tbody><tr>'
            f'<td>{escape(value_text(observation))}</td>'
            '<td>Largest number of simultaneously open braces counted by Majordomo.</td>'
            '</tr></tbody></table>')


def register(registry):
    registry.register_metric(MetricDefinition(
        'majordomo.max_nesting_depth', 1, 'Maximum brace nesting depth', 'brace levels',
        'Maximum over one concatenated submission (sorted .pde files), not a student or cohort average.',
        'Majordomo 4.5.17 compute_metrics / _count_max_nesting; archived '
        'result.metrics.max_nesting_depth. Calculator SHA-256: '
        '7e4d37344ca039586223024c1238d9b30679e8a11a0314cc6ea3096e7b091bcb.',
        'Existing brace-counting heuristic includes function/class/block/initializer braces. '
        'It attempts to ignore strings, characters and comments; it is not a parser, '
        'control-flow complexity score or evidence of learning. Malformed source can still yield a number.',
        1, extract))
    registry.register_presentation(PresentationDefinition(
        'prototype.brace_depth_table', 1, ('majordomo.max_nesting_depth',), render_depth))
