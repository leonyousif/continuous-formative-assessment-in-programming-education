"""Reproduce the pre-digest first-delivery gap; run only before upgrading the copied plugin."""
import hashlib
import json
import uuid
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import Request, build_opener, ProxyHandler

from connector import ROOT, envelope


def request(token, function, **fields):
    data = urlencode(dict(wstoken=token, moodlewsrestformat='json', wsfunction=function, **fields)).encode()
    # These tests must reach loopback directly, regardless of host proxy settings.
    with build_opener(ProxyHandler({})).open(
            Request('http://127.0.0.1:8081/webservice/rest/server.php', data=data,
                    headers={'Host': 'localhost:8081'}), timeout=45) as response:
        return {'http_status': response.status, 'body': json.load(response)}


def main():
    original = json.loads(envelope('a1_main'))
    original['result_id'] = hashlib.sha256(('baseline-' + uuid.uuid4().hex).encode()).hexdigest()
    intended = json.dumps(original, sort_keys=True, separators=(',', ':'))
    original['result']['metrics']['code_lines'] = 999999
    corrupted = json.dumps(original, sort_keys=True, separators=(',', ':'))
    token = (ROOT / 'runtime/token.txt').read_text().strip()
    saved = request(token, 'local_revisioningest_put', envelope=corrupted)
    readback = request(token, 'local_revisioningest_verify', resultkey=original['result_id'])
    retry = request(token, 'local_revisioningest_put', envelope=intended)
    assert saved['body']['status'] == 'stored', saved
    assert readback['body']['status'] == 'current' and readback['body']['envelope'] == corrupted, readback
    assert retry['body']['errorcode'] == 'invalidparameter', retry
    record = {'tested_at_utc': datetime.now(timezone.utc).isoformat(), 'contract': 'original, no sender digest',
              'result_id': original['result_id'], 'mutation': 'metrics.code_lines = 999999 before first delivery',
              'put': saved, 'readback': {'http_status': readback['http_status'], 'status': readback['body']['status'],
                                       'exact_corrupted_bytes': True}, 'correct_retry': retry,
              'intended_sha256': hashlib.sha256(intended.encode()).hexdigest(),
              'corrupted_sha256': hashlib.sha256(corrupted.encode()).hexdigest()}
    output = ROOT / 'evidence/first_delivery_baseline.json'
    output.parent.mkdir(exist_ok=True)
    if output.exists():
        raise RuntimeError('Baseline evidence already exists; choose a fresh evidence path rather than overwrite it')
    output.write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(record, indent=2))


if __name__ == '__main__':
    main()
