"""Copy only public synthetic evidence. No services, tokens or Task 2 code imports."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parents[1]
TASK2 = PROJECT / 'integration_feasibility/task2'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def protected_paths():
    # Record all Task 2 experiment code/evidence, excluding disposable private runtime
    # and the separately versioned dependency checkout. Never read credential contents.
    paths = [p for p in TASK2.rglob('*') if p.is_file()
             and p.relative_to(TASK2).parts[0] not in {'runtime', 'vendor', '__pycache__'}
             and '__pycache__' not in p.parts]
    provenance = json.loads((TASK2 / 'evidence/analysis/provenance.json').read_text())
    paths += [Path(p) for p in provenance['source_sha256']]
    return sorted(set(paths))


def main():
    target = ROOT / 'inputs'
    if target.exists():
        raise SystemExit('inputs already exists; preserved capture is immutable. Use verify.py to check it.')
    started = datetime.now(timezone.utc).isoformat()
    provenance = json.loads((TASK2 / 'evidence/analysis/provenance.json').read_text())
    drift = {p: {'expected': expected, 'observed': sha(p) if Path(p).is_file() else None}
             for p, expected in provenance['source_sha256'].items()
             if not Path(p).is_file() or sha(p) != expected}
    write_json(ROOT / 'evidence/source-drift.json', {'checked_at_utc': started, 'drift': drift})
    calculator = next(p for p in provenance['source_sha256'] if p.endswith('metrics\\calculator.py'))
    if calculator in drift:
        raise SystemExit('Calculator drift: capture stopped; see evidence/source-drift.json')
    protected = {str(p): sha(p) for p in protected_paths()}
    write_json(ROOT / 'evidence/protected-before.json', protected)
    files = [TASK2 / 'evidence/analysis/provenance.json', TASK2 / 'evidence/final-reconciliation.json']
    for fixture in ('a1', 'a2', 'b1', 'invalid'):
        files += [TASK2 / f'evidence/analysis/{fixture}.majordomo.json']
        files += list((TASK2 / f'fixtures/{fixture}').glob('*.pde'))
    manifest_files = {}
    for source in files:
        relative = source.relative_to(TASK2)
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        manifest_files[relative.as_posix()] = {'source': str(source), 'sha256': sha(destination)}
    records = {name: json.loads((target / f'evidence/analysis/{name}.majordomo.json').read_text())
               for name in ('a1', 'a2', 'b1', 'invalid')}
    receipts = json.loads((target / 'evidence/final-reconciliation.json').read_text())['receipts']
    bindings = {}
    envelopes = []
    for receipt in receipts:
        matches = [name for name, result in records.items() if result['content_hash'] == receipt['source_content_hash']]
        if len(matches) != 1:
            raise RuntimeError('Receipt must identify one fixture by content hash')
        name = matches[0]
        bindings[receipt['binding']] = {'fixture': name, 'identity': receipt['identity'],
                                        'content_hash': receipt['source_content_hash']}
        envelopes.append({'schema_version': 1, 'binding_key': receipt['binding'],
                          'identity': receipt['identity'], 'state': receipt['state'], 'result': records[name]})
    write_json(target / 'bindings.json', {'bindings': bindings})
    write_json(target / 'envelopes.json', envelopes)
    write_json(target / 'manifest.json', {'captured_at_utc': started, 'files': manifest_files,
               'derived_files': {name: sha(target / name) for name in ('bindings.json', 'envelopes.json')}})
    write_json(ROOT / 'evidence/effort.json', {'started_at_utc': started, 'phases': [],
               'basis': 'Observed agent session wall-clock intervals; includes commands and review. Not human hours.'})
    print(f'Captured {len(files)} files and {len(bindings)} synthetic bindings; source drift: {len(drift)}')


if __name__ == '__main__':
    main()
