import json
from connector import ROOT, call, envelope

token = (ROOT / 'runtime/token.txt').read_text().strip()
key = json.loads(envelope('a1_main'))['result_id']
assert call(token, 'local_revisioningest_verify', resultkey=key)['status'] == 'stale'
print('Changed timestamp was reported stale.')
