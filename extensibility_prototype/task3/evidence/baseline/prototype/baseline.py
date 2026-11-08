"""Initial metric and generic scalar presentation, before the extension exists."""
from html import escape
from .core import MetricDefinition, PresentationDefinition, value_text


def code_lines(context):
    return context.result.get('metrics', {}).get('code_lines')


def scalar(metric, observation):
    return f'<p class="value">{escape(value_text(observation))}</p>'


def register(registry):
    registry.register_metric(MetricDefinition(
        'majordomo.code_lines', 1, 'Code lines', 'lines',
        'One concatenated Processing submission, with sorted .pde files.',
        'Majordomo 4.5.17 compute_metrics; archived result.metrics.code_lines. '
        'Calculator SHA-256: 7e4d37344ca039586223024c1238d9b30679e8a11a0314cc6ea3096e7b091bcb.',
        'Existing heuristic line count after blank and comment lines; not an assessment score.',
        1, code_lines))
    registry.register_presentation(PresentationDefinition(
        'prototype.scalar', 1, ('majordomo.code_lines',), scalar))
