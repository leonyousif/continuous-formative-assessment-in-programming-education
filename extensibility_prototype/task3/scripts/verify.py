"""Reconcile sources, calculator, frozen core and protected external artifacts."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
import argparse
import difflib
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

from prototype.core import digest, freeze
from prototype.demo import ROOT, build_registry, document, load_inputs, render_record
from scripts.capture_inputs import sha, write_json
from scripts.run_output import run_dir

sys.dont_write_bytecode = True


def load_calculator():
    provenance = json.loads((ROOT / 'inputs/evidence/analysis/provenance.json').read_text())
    original = next(p for p in provenance['source_sha256'] if p.endswith('metrics\\calculator.py'))
    path = Path(os.environ.get('TASK3_CALCULATOR', original))
    expected = provenance['source_sha256'][original]
    if not path.is_file() or sha(path) != expected:
        raise RuntimeError('Calculator source drift: refusing to load a different calculation')
    spec = importlib.util.spec_from_file_location('task3_verified_calculator', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, {'path': str(path), 'sha256': expected}


def check_inputs():
    manifest = json.loads((ROOT / 'inputs/manifest.json').read_text())
    for name, info in manifest['files'].items():
        if sha(ROOT / 'inputs' / name) != info['sha256']:
            raise RuntimeError(f'Captured input changed: {name}')
    for name, expected in manifest['derived_files'].items():
        if sha(ROOT / 'inputs' / name) != expected:
            raise RuntimeError(f'Derived input changed: {name}')
    return len(manifest['files']) + len(manifest['derived_files'])


def check_protected():
    before = json.loads((ROOT / 'evidence/protected-before.json').read_text())
    after = {p: sha(p) if Path(p).is_file() else None for p in before}
    changed = [p for p in before if before[p] != after[p]]
    write_json(run_dir() / 'protected-after.json', after)
    if changed:
        raise RuntimeError(f'Protected input drift detected: {changed}')
    return len(before)


def check_baseline():
    archive = ROOT / 'evidence/baseline'
    manifest = json.loads((archive / 'manifest.json').read_text())
    if manifest['extension_exists']:
        raise RuntimeError('Baseline did not precede the extension')
    changed = []
    for name, expected in manifest['sha256'].items():
        if sha(archive / name) != expected:
            raise RuntimeError(f'Baseline archive changed: {name}')
        if sha(ROOT / name) != expected:
            changed.append(name)
    # Only the CLI entry point now selects a per-run output directory.
    demo = Path('prototype/demo.py')
    if (archive / demo).read_bytes().split(b'def main():')[0] != (ROOT / demo).read_bytes().split(b'def main():')[0]:
        raise RuntimeError('The frozen renderer changed')
    if changed != ['prototype/configuration.py', 'prototype/demo.py']:
        raise RuntimeError(f'Unexpected changes to frozen baseline: {changed}')
    diff = ''.join(difflib.unified_diff((archive / changed[0]).read_text().splitlines(True),
                                     (ROOT / changed[0]).read_text().splitlines(True),
                                     fromfile='baseline/configuration.py', tofile='extended/configuration.py'))
    (run_dir() / 'registration.diff').write_text(diff, encoding='utf-8')
    frozen_modules = {Path(name).relative_to('prototype').as_posix() for name in manifest['sha256'] if name.startswith('prototype/')}
    current = {p.relative_to(ROOT / 'prototype').as_posix() for p in (ROOT / 'prototype').rglob('*.py')}
    additions = sorted(current - frozen_modules)
    if additions != ['extensions/__init__.py', 'extensions/nesting_depth.py']:
        raise RuntimeError(f'Unexpected production module additions: {additions}')
    return {'changed_frozen_files': changed, 'new_prototype_files': additions,
            'core_changed': False, 'baseline_output_unchanged': True}


CALCULATOR_CASES = [
    ('empty_source', '', 0),
    ('nested_blocks', 'void f(){ if(true){ for(;;){ } } }', 3),
    ('line_comments', 'void f(){ // {{{\n }', 1),
    ('block_comments', 'void f(){ /* {{{ */ }', 1),
    ('quoted_braces', 'void f(){ String s="{{{"; }', 1),
    ('character_brace', "void f(){ char x='{'; }", 1),
    ('escaped_quote', r'void f(){ String s="\"{{"; }', 1),
    ('initializer_counts', 'void f(){ int[] a={1,2}; }', 2),
    ('unclosed_braces', '{{', 2),
    ('unmatched_closing_clamps_zero', '}{{', 2),
    ('even_backslash_quote_limitation', r'void f(){ String s="\\"; if(true){ } }', 1),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--full', action='store_true', help='Require the original research environment')
    args = parser.parse_args()
    run = run_dir()
    checks = {'captured_files_verified': check_inputs(), 'baseline': check_baseline(),
              'mode': 'full' if args.full else 'offline'}
    if os.environ.get('REGISTRY_RUN_ID'):
        for name in ('baseline.html', 'baseline.json', 'extended.html', 'extended.json'):
            original = (ROOT / 'output' / name).read_text(encoding='utf-8')
            if (run / name).read_text(encoding='utf-8') != original:
                raise RuntimeError(f'Regenerated demo differs from recorded output: {name}')
        checks['demo_outputs_verified'] = 4
    if args.full:
        verify_external(checks)
    checks['verified_at_utc'] = datetime.now(timezone.utc).isoformat()
    checks['passed'] = True
    write_json(run / 'verification.json', checks)
    print(f"Verified {checks['captured_files_verified']} inputs and frozen baseline ({checks['mode']}).")


def verify_external(checks):
    calculator, calculator_source = load_calculator()
    bindings, sources, envelopes = load_inputs()
    from prototype.core import context_from_envelope
    registry, entries = build_registry(True)
    reconciled = []
    for fixture, result in sources.items():
        folder = ROOT / 'inputs/fixtures' / fixture
        computed = calculator.compute_metrics(calculator.read_source_code(folder))
        if computed != result['metrics']:
            raise RuntimeError(f'Calculator metrics differ for {fixture}')
        if calculator.compute_content_hash(folder) != result['content_hash']:
            raise RuntimeError(f'Content hash differs for {fixture}')
        expected = {'a1': 1, 'a2': 3, 'b1': 1, 'invalid': 1}[fixture]
        if computed['max_nesting_depth'] != expected:
            raise RuntimeError(f'Unexpected fixture depth for {fixture}')
        reconciled.append({'fixture': fixture, 'depth': expected, 'all_metric_values_equal': True,
                           'metric_count': len(computed), 'content_hash_equal': True})
    cases = []
    for name, source, expected in CALCULATOR_CASES:
        metrics = calculator.compute_metrics(source)
        observed = metrics['max_nesting_depth']
        if observed != expected:
            raise RuntimeError(f'{name}: expected calculator output {expected}, observed {observed}')
        # Feed the known calculator result through the registered extension, using a
        # clearly synthetic Context, not the strict captured-envelope loader.
        context = context_from_envelope(envelopes[0], bindings, sources)
        synthetic = {'metrics': metrics}
        context = replace(context, result=freeze(synthetic), content_hash=hashlib.sha256(source.encode()).hexdigest(),
                          source_result_ref=digest(synthetic), envelope_ref=f'synthetic:{name}')
        observation = registry.observe('majordomo.max_nesting_depth', context)
        if observation.value != observed:
            raise RuntimeError(f'Extension differs for {name}')
        cases.append({'case': name, 'source': source, 'expected_calculator_output': expected,
                       'observed': observed, 'registered_extension_equal': True})
    checks['calculator_source'] = calculator_source
    checks['fixture_reconciliation'] = reconciled
    checks['calculator_cases'] = cases
    # Produce visible missing/zero cases without relabelling captured evidence.
    context = context_from_envelope(envelopes[0], bindings, sources)
    html = []
    for name, metrics in [('synthetic_zero', calculator.compute_metrics('')), ('synthetic_missing', {})]:
        result = {'metrics': metrics}
        synthetic = replace(context, identity=freeze({key: 0 for key in context.identity}),
                            result=freeze(result), content_hash='synthetic:no-assessment-content',
                            source_result_ref=digest(result), envelope_ref=f'synthetic:{name}')
        html.append(render_record(name, synthetic, registry, entries)[0])
    (run_dir() / 'edge-cases.html').write_text(document('Synthetic missing and zero examples',
        '<p>All-zero identifiers are placeholders. These are isolated display tests, not assessed attempts.</p>' + '\n'.join(html)), encoding='utf-8')
    checks['protected_external_files_unchanged'] = check_protected()


if __name__ == '__main__':
    main()
