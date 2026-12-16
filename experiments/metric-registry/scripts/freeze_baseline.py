"""Run baseline checks and archive the actual pre-extension core and outputs."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from capture_inputs import ROOT, sha, write_json
from run_output import run_dir


def main():
    archive = ROOT / 'evidence/baseline'
    if archive.exists():
        raise SystemExit('Baseline archive already exists; never overwrite the pre-extension evidence.')
    process = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_baseline.py', '-v'],
                             cwd=ROOT, capture_output=True, text=True)
    if process.returncode:
        print(process.stdout + process.stderr)
        raise SystemExit(process.returncode)
    run = run_dir()
    subprocess.run([sys.executable, '-B', '-m', 'prototype.demo'], cwd=ROOT, check=True,
                   env=dict(os.environ, REGISTRY_RUN_ID=run.name))
    archive.mkdir(parents=True)
    (archive / 'tests.log').write_text(process.stdout + process.stderr, encoding='utf-8')
    files = list((ROOT / 'prototype').glob('*.py')) + [ROOT / 'tests/test_baseline.py']
    files += [run / 'baseline.html', run / 'baseline.json']
    hashes = {}
    for source in files:
        relative = Path('output') / source.name if source.parent == run else source.relative_to(ROOT)
        destination = archive / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        hashes[relative.as_posix()] = sha(source)
    now = datetime.now(timezone.utc).isoformat()
    write_json(archive / 'manifest.json', {'frozen_at_utc': now, 'sha256': hashes,
               'extension_exists': (ROOT / 'prototype/extensions/nesting_depth.py').exists()})
    effort = json.loads((ROOT / 'evidence/effort.json').read_text())
    effort['phases'].append({'phase': 'core_and_baseline', 'started_at_utc': effort['started_at_utc'],
                             'ended_at_utc': now})
    write_json(ROOT / 'evidence/effort.json', effort)
    print(process.stdout + process.stderr)
    print('Baseline frozen before extension implementation.')


if __name__ == '__main__':
    main()
