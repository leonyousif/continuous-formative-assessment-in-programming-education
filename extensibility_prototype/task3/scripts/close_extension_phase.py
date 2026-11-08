"""Record observed phase boundary after registration tests, before evaluation work."""
from datetime import datetime, timezone
import json
import subprocess
import sys

from capture_inputs import ROOT, write_json


def main():
    effort = json.loads((ROOT / 'evidence/effort.json').read_text())
    if any(p['phase'] == 'extension_module_and_registration' for p in effort['phases']):
        raise SystemExit('Extension phase already recorded')
    # Correct the session start to the observed clock read before initial exploration
    # and baseline authoring; capture_inputs ran after baseline code was written.
    effort['capture_started_at_utc'] = effort['started_at_utc']
    effort['started_at_utc'] = '2026-10-27T05:37:26+00:00'
    effort['phases'][0]['started_at_utc'] = effort['started_at_utc']
    effort['start_basis'] = 'clock tool observation before initial source inspection and core implementation'
    process = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-v'],
                             cwd=ROOT, capture_output=True, text=True)
    (ROOT / 'evidence/extension-tests.log').write_text(process.stdout + process.stderr, encoding='utf-8')
    if process.returncode:
        print(process.stdout + process.stderr)
        raise SystemExit(process.returncode)
    end = datetime.now(timezone.utc).isoformat()
    effort['phases'].append({'phase': 'extension_module_and_registration',
                             'started_at_utc': effort['phases'][0]['ended_at_utc'], 'ended_at_utc': end})
    write_json(ROOT / 'evidence/effort.json', effort)
    print(process.stdout + process.stderr)


if __name__ == '__main__':
    main()
