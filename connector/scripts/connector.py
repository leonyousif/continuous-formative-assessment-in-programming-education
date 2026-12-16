"""Send captured synthetic Task 2 results to the isolated revision-ingestion site."""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PROJECT = ROOT.parent
TASK2 = PROJECT / 'experiments/moodle-comments'
PLUGIN = PROJECT / 'moodle/local/revisioningest'
RUNS = PROJECT / 'runs'


def envelope(binding_key, manifest_path=TASK2 / 'runtime/manifest.json'):
    # The runtime manifest records the restored b1 revision after the Task 2 mutation check.
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    binding = manifest['bindings'][binding_key]
    result = json.loads((TASK2 / 'evidence/analysis' / (binding['fixture'] + '.majordomo.json')).read_text(encoding='utf-8'))
    body = {'schema_version': 1, 'identity': binding['identity'], 'content_hash': binding['content_hash'],
            'state': result['analysis_state'], 'result': result}
    identity = json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(',', ':')).encode()
    body['result_id'] = hashlib.sha256(identity).hexdigest()
    return json.dumps(body, sort_keys=True, ensure_ascii=True, separators=(',', ':'))


def call(token, function, *, port=8081, **kwargs):
    if function == 'local_revisioningest_put':
        # Compute before transport; this detects changed bytes, not dishonest analysis.
        kwargs.setdefault('payloadsha256', hashlib.sha256(kwargs['envelope'].encode('utf-8')).hexdigest())
    data = {'wstoken': token, 'moodlewsrestformat': 'json', 'wsfunction': function, **kwargs}
    request = Request(f'http://localhost:{int(port)}/webservice/rest/server.php', data=urlencode(data).encode())
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    if 'exception' in result:
        raise RuntimeError(result.get('message', result['exception']))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('binding', choices=['a1_main', 'a2_main', 'b1_main', 'a1_other', 'invalid_other'])
    args = parser.parse_args()
    token = (ROOT / 'runtime/token.txt').read_text().strip()
    raw = envelope(args.binding)
    saved = call(token, 'local_revisioningest_put', envelope=raw)
    verified = call(token, 'local_revisioningest_verify', resultkey=saved['resultkey'])
    assert verified['envelope'] == raw
    print(json.dumps({'binding': args.binding, 'saved': saved['status'], 'verification': verified['status']}))
