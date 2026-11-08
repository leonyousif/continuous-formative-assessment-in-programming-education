"""Version-1 in-process metric and presentation registration API.

Extensions are trusted Python code, not sandboxed plugins. Input JSON is data.
The source result is copied and recursively frozen before extraction.
"""
from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from html import escape
import hashlib
import json
import re
from types import MappingProxyType

API_VERSION = 1
STATES = {'waiting', 'processing', 'available', 'error'}
IDENTITY_FIELDS = ('course_id', 'course_module_id', 'assignment_id', 'user_id',
                   'submission_id', 'attempt_number', 'modified_at')


class Incompatible(ValueError):
    """Invalid registration or input contract."""


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def freeze(value):
    if isinstance(value, dict):
        return MappingProxyType({key: freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(freeze(item) for item in value)
    return value


@dataclass(frozen=True)
class Context:
    contract_version: int
    state: str
    analysis_state: str
    identity: Mapping
    content_hash: str
    source_result_ref: str
    envelope_ref: str
    result: Mapping


def context_from_envelope(envelope, bindings, source_records):
    """Validate copied Task 2 data against separately captured bindings/results.

    This is local archive validation, not authentication or a concurrency check.
    """
    if type(envelope.get('schema_version')) is not int or envelope['schema_version'] != API_VERSION:
        raise Incompatible('Unsupported input contract version')
    if envelope.get('state') not in STATES:
        raise Incompatible('Unknown assessment state')
    binding = bindings.get(envelope.get('binding_key'))
    if binding is None or envelope.get('identity') != binding['identity']:
        raise Incompatible('Attempt identity does not match captured binding')
    identity = envelope['identity']
    if set(identity) != set(IDENTITY_FIELDS) or any(type(v) is not int or v < 0 for v in identity.values()):
        raise Incompatible('Incomplete or invalid attempt identity')
    result = envelope.get('result')
    if result != source_records[binding['fixture']] or result['content_hash'] != binding['content_hash']:
        raise Incompatible('Source result or content hash differs from captured record')
    if result.get('analysis_state') not in {'available', 'error'}:
        raise Incompatible('Unknown source analysis state')
    if envelope['state'] == 'available' and result['analysis_state'] != 'available':
        raise Incompatible('Error analysis cannot become final available feedback')
    snapshot = json.loads(canonical(result))
    return Context(API_VERSION, envelope['state'], result['analysis_state'], freeze(dict(identity)),
                   result['content_hash'], digest(result), digest(envelope), freeze(snapshot))


@dataclass(frozen=True)
class MetricDefinition:
    identifier: str
    version: int
    label: str
    units: str
    counting_basis: str
    provenance: str
    explanation: str
    input_contract_version: int
    extract: Callable[[Context], int | None]


@dataclass(frozen=True)
class MetricObservation:
    metric_id: str
    metric_version: int
    value: int | None
    missing_reason: str | None
    state: str
    analysis_state: str
    identity: Mapping
    content_hash: str
    source_result_ref: str
    envelope_ref: str
    provisional: bool


@dataclass(frozen=True)
class PresentationDefinition:
    identifier: str
    version: int
    metric_ids: tuple[str, ...]
    render: Callable[[MetricDefinition, MetricObservation], str]


def observe(metric, context):
    if context.contract_version != metric.input_contract_version:
        raise Incompatible('Metric and input contract versions differ')
    value, reason = None, None
    if context.state in {'waiting', 'processing'}:
        reason = {'waiting': 'Waiting for scheduled run.', 'processing': 'Analysis in progress.'}[context.state]
    else:
        try:
            value = metric.extract(context)
            if value is None:
                reason = 'Metric unavailable in source record.'
            elif type(value) is not int or value < 0:
                value, reason = None, 'Invalid metric value in source record.'
        except Exception as exc:
            value, reason = None, f'Metric extraction failed ({type(exc).__name__}).'
    return MetricObservation(metric.identifier, metric.version, value, reason, context.state,
                             context.analysis_state, context.identity, context.content_hash,
                             context.source_result_ref, context.envelope_ref, context.state == 'error')


def value_text(observation):
    if observation.value is None:
        return observation.missing_reason or 'Unavailable.'
    return str(observation.value) + (' (provisional)' if observation.provisional else '')


def render_card(metric, observation, presenter):
    if metric.identifier not in presenter.metric_ids or observation.metric_id != metric.identifier:
        raise Incompatible('Presenter and metric are incompatible')
    try:
        body = presenter.render(metric, observation)
        if not isinstance(body, str):
            raise TypeError('Presenter must return HTML text')
    except Exception as exc:
        body = f'<p>Presentation unavailable ({escape(type(exc).__name__)}).</p>'
    provenance = escape(metric.provenance)
    return (f'<section class="metric" data-metric="{escape(metric.identifier, quote=True)}">'
            f'<h3>{escape(metric.label)}</h3>{body}'
            f'<p>Units: {escape(metric.units)}. Counting basis: {escape(metric.counting_basis)}</p>'
            f'<p>{escape(metric.explanation)}</p><details><summary>Metric provenance</summary>'
            f'<p>{provenance}</p><p>Metric version {metric.version}; presenter '
            f'{escape(presenter.identifier)} version {presenter.version}.</p></details></section>')


class Registry:
    def __init__(self):
        self._metrics = {}
        self._presentations = {}

    @property
    def metrics(self):
        return MappingProxyType(self._metrics)

    @property
    def presentations(self):
        return MappingProxyType(self._presentations)

    def register_metric(self, definition):
        if definition.identifier in self._metrics:
            raise Incompatible('Duplicate metric identifier')
        if not re.fullmatch(r'[a-z][a-z0-9_.]*', definition.identifier):
            raise Incompatible('Invalid metric identifier')
        if type(definition.version) is not int or definition.version < 1:
            raise Incompatible('Invalid metric version')
        if type(definition.input_contract_version) is not int or definition.input_contract_version != API_VERSION:
            raise Incompatible('Unsupported metric input contract')
        if not all(isinstance(s, str) and s.strip() for s in (definition.label, definition.units,
                   definition.counting_basis, definition.provenance, definition.explanation)) or not callable(definition.extract):
            raise Incompatible('Incomplete metric definition')
        self._metrics[definition.identifier] = definition

    def register_presentation(self, definition):
        if definition.identifier in self._presentations:
            raise Incompatible('Duplicate presentation identifier')
        if not re.fullmatch(r'[a-z][a-z0-9_.]*', definition.identifier):
            raise Incompatible('Invalid presentation identifier')
        if type(definition.version) is not int or definition.version < 1 or not callable(definition.render):
            raise Incompatible('Invalid presentation definition')
        if not definition.metric_ids or any(key not in self._metrics for key in definition.metric_ids):
            raise Incompatible('Presenter references an unregistered metric')
        self._presentations[definition.identifier] = definition

    def observe(self, metric_id, context):
        return observe(self._metrics[metric_id], context)

    def render(self, metric_id, presentation_id, observation):
        return render_card(self._metrics[metric_id], observation, self._presentations[presentation_id])
