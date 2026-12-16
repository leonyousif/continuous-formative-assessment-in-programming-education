"""Bounded synthetic checks against the isolated site; no archived evidence is changed."""
import copy
import json
from connector import TASK2, ROOT, call, envelope

token = (ROOT / 'runtime/token.txt').read_text().strip()
passed = []

def put(raw):
    return call(token, 'local_revisioningest_put', envelope=raw)

def rejected(name, value):
    try:
        put(json.dumps(value, sort_keys=True, separators=(',', ':')))
    except RuntimeError:
        passed.append(name)
        return
    raise AssertionError(name + ' unexpectedly accepted')

for key in ['a1_main', 'a2_main', 'b1_main', 'a1_other', 'invalid_other']:
    raw = envelope(key)
    item = put(raw)
    check = call(token, 'local_revisioningest_verify', resultkey=item['resultkey'])
    assert check['status'] == 'current' and check['envelope'] == raw
    assert put(raw)['status'] == 'existing'
    passed.append('reconcile and retry: ' + key)

base = json.loads(envelope('a1_main'))
for name, field, value in [('wrong user', 'user_id', 4), ('wrong assignment', 'assignment_id', 2),
                           ('wrong submission', 'submission_id', 999999), ('changed timestamp', 'modified_at', 1)]:
    e = copy.deepcopy(base)
    e['identity'][field] = value
    rejected(name, e)
e = copy.deepcopy(base); e['schema_version'] = 2; rejected('unknown schema', e)
e = copy.deepcopy(base); e['result']['configuration_sha256'] = '0' * 64; rejected('unknown configuration', e)
e = copy.deepcopy(base); e['content_hash'] = e['result']['content_hash'] = '0' * 64; rejected('changed source', e)
e = copy.deepcopy(base); e['result']['rules']['invented'] = 'unknown'; rejected('invalid outcome', e)
e = copy.deepcopy(base); e['result']['metrics']['code_lines'] = 999; rejected('conflicting retry', e)
e = json.loads(envelope('invalid_other')); e['state'] = 'available'; rejected('parser error reported available', e)
for principal in ['student', 'outsider']:
    denied_token = (ROOT / 'runtime' / (principal + '-token.txt')).read_text().strip()
    for function, fields in [('local_revisioningest_put', {'envelope': envelope('a1_main')}),
                             ('local_revisioningest_verify', {'resultkey': base['result_id']})]:
        try:
            call(denied_token, function, **fields)
        except RuntimeError:
            passed.append(principal + ' denied ' + function)
        else:
            raise AssertionError(principal + ' unexpectedly permitted ' + function)
print(json.dumps({'passed': passed, 'count': len(passed)}, indent=2))
