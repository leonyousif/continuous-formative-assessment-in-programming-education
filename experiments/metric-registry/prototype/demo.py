from __future__ import annotations

import argparse
from dataclasses import asdict
from html import escape
from importlib import import_module
import json
from pathlib import Path

from .core import Registry, context_from_envelope
from .configuration import BASELINE, EXTENSIONS

ROOT = Path(__file__).resolve().parents[1]


def load_inputs():
    folder = ROOT / 'inputs'
    bindings = json.loads((folder / 'bindings.json').read_text())['bindings']
    sources = {name: json.loads((folder / f'evidence/analysis/{name}.majordomo.json').read_text())
               for name in ('a1', 'a2', 'b1', 'invalid')}
    envelopes = json.loads((folder / 'envelopes.json').read_text())
    return bindings, sources, envelopes


def build_registry(extended=False):
    registry = Registry()
    entries = BASELINE + (EXTENSIONS if extended else [])
    for module, _, _ in entries:
        import_module(module).register(registry)
    return registry, entries


def scenarios():
    bindings, sources, envelopes = load_inputs()
    records = [(envelope['binding_key'], envelope) for envelope in envelopes]
    # Explicit simulated lifecycle variants; do not claim fresh scheduler execution.
    for state in ('waiting', 'processing'):
        envelope = {**envelopes[0], 'state': state}
        records.append((f"{envelope['binding_key']}_{state}_simulated", envelope))
    return [(label, context_from_envelope(envelope, bindings, sources)) for label, envelope in records]


def serialise(observation):
    return {name: dict(getattr(observation, name)) if name == 'identity' else getattr(observation, name)
            for name in observation.__dataclass_fields__}


def render_record(label, context, registry, entries):
    identity = context.identity
    parts = [f'<article><h2>{escape(label)}</h2><p>Assignment {identity["assignment_id"]}; '
             f'user {identity["user_id"]}; attempt {identity["attempt_number"] + 1}; '
             f'submission {identity["submission_id"]}. State: {escape(context.state)}.</p>']
    if context.state == 'error':
        parts.append('<p class="notice">Processing error: source metrics are provisional.</p>')
    observations = []
    for _, metric_id, presentation_id in entries:
        observation = registry.observe(metric_id, context)
        observations.append(serialise(observation))
        parts.append(registry.render(metric_id, presentation_id, observation))
    parts.append('<details><summary>Result association</summary><pre>' + escape(json.dumps({
        'identity': dict(identity), 'source_content_hash': context.content_hash,
        'source_result_ref': context.source_result_ref, 'envelope_ref': context.envelope_ref,
    }, indent=2)) + '</pre></details></article>')
    return '\n'.join(parts), observations


def document(title, body):
    return ('<!doctype html><html lang="en"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{escape(title)}</title><style>'
            'body{font:16px/1.5 system-ui,sans-serif;max-width:980px;margin:32px auto;padding:0 20px;color:#18232f;background:#f4f6f8}'
            'article{background:white;border:1px solid #c6cfd8;border-radius:8px;padding:20px;margin:24px 0}'
            '.metric{border-top:1px solid #d5dce3;margin-top:20px}.value{font-size:1.5rem;font-weight:600}'
            'details{margin:12px 0}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:.8rem}'
            'table{border-collapse:collapse}td,th{border:1px solid #b6c0ca;padding:8px;text-align:left}'
            '.notice{padding:12px;background:#fff1d6}summary{cursor:pointer}</style>'
            f'<body><h1>{escape(title)}</h1><p>Standalone Task 3 prototype. Synthetic archived records; '
            'no live Moodle integration verified. Waiting/processing examples are simulated.</p>'
            + body + '</body></html>')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--extended', action='store_true')
    args = parser.parse_args()
    registry, entries = build_registry(args.extended)
    records, observations = [], {}
    for label, context in scenarios():
        html, values = render_record(label, context, registry, entries)
        records.append(html)
        observations[label] = values
    from scripts.run_output import run_dir
    output = run_dir()
    name = 'extended' if args.extended else 'baseline'
    (output / f'{name}.html').write_text(document(f'Task 3 — {name} metrics', '\n'.join(records)), encoding='utf-8')
    (output / f'{name}.json').write_text(json.dumps(observations, indent=2) + '\n', encoding='utf-8')
    print(f'{name}: {len(records)} scenarios; {len(entries)} registered metrics/presenters')


if __name__ == '__main__':
    main()
