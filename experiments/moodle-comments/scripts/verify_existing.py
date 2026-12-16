"""Repeatable reconciliation of already-seeded local records (no new attempt)."""
import json

from connector import ROOT, run_dir, Moodle, load_json, make_envelope, publish
from extended_experiment import check_fidelity, php_state


def main():
    manifest = load_json(ROOT / 'runtime/manifest.json')
    client = Moodle(load_json(ROOT / 'runtime/tokens.json')['connector'])
    receipts = []
    fidelity = []
    for key in manifest['bindings']:
        state = 'error' if manifest['bindings'][key]['fixture'] == 'invalid' else 'available'
        receipts.append(publish(client, make_envelope(manifest, key, state), manifest))
        fidelity.append(check_fidelity(client, manifest, key, state))
    snapshot = php_state('snapshot', 'final')
    assert snapshot['numeric_grade_records'] == 0
    report = {'receipts': receipts, 'fidelity': fidelity, 'database_snapshot': snapshot}
    (run_dir() / 'final-reconciliation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps({'records_reconciled': len(fidelity),
                      'rules_reconciled': sum(item['rules_reconciled'] for item in fidelity),
                      'metrics_reconciled': sum(item['metrics_reconciled'] for item in fidelity),
                      'snapshot': snapshot}, indent=2))


if __name__ == '__main__':
    main()
