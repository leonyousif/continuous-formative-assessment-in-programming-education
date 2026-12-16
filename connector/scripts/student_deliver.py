"""Deliver captured results only to the separate synthetic student-view course."""
import hashlib
import json
from connector import ROOT, TASK2, call

manifest = json.loads((ROOT / 'runtime/student-manifest.json').read_text(encoding='utf-8'))
token = (ROOT / 'runtime/token.txt').read_text().strip()
for name, binding in manifest['bindings'].items():
    result = json.loads((TASK2 / 'evidence/analysis' / (binding['fixture'] + '.majordomo.json')).read_text(encoding='utf-8'))
    body = {'schema_version': 1, 'identity': binding['identity'], 'content_hash': binding['content_hash'],
            'state': result['analysis_state'], 'result': result}
    body['result_id'] = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode()).hexdigest()
    raw = json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(',', ':'))
    response = call(token, 'local_revisioningest_put', envelope=raw)
    check = call(token, 'local_revisioningest_verify', resultkey=response['resultkey'])
    if check['status'] != 'current' or check['envelope'] != raw:
        raise RuntimeError('Reconciliation failed for ' + name)
    print(name + ': ' + response['status'] + ', current')
