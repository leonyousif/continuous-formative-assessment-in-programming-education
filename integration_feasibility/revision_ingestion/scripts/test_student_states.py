"""Controlled student-view state/access checks in the isolated synthetic course."""
import argparse
import copy
import hashlib
import json
import os
import subprocess

from connector import ROOT, TASK2
from test_student import Page, StudentEvidence, get, manifest, session, source_rules


def serial(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'))


binding = manifest['bindings']['a1_main']
source, _ = source_rules('a1')
body = {'schema_version': 1, 'identity': binding['identity'], 'content_hash': binding['content_hash'],
        'state': source['analysis_state'], 'result': source}
body['result_id'] = hashlib.sha256(serial(body).encode()).hexdigest()
key = body['result_id']
env = dict(os.environ, REVISION_MOODLE_ROOT=str(ROOT / 'runtime/moodle'), TASK2_DATAROOT=str(ROOT / 'runtime/moodledata'),
           TASK2_DB_HOST='127.0.0.1', TASK2_DB_PORT='55433')
env['TASK2_DB_PASSWORD'] = json.loads((ROOT / 'runtime/credentials.json').read_text())['database']
php = TASK2 / 'runtime/php/php.exe'
ini = TASK2 / 'runtime/php/php.ini'


def fixture(action, **params):
    proc = subprocess.run([str(php), '-c', str(ini), str(ROOT / 'scripts/student_fixture.php')],
                          input=json.dumps({'action': action, 'key': key, **params}), text=True,
                          encoding='utf-8', capture_output=True, env=env, timeout=30, creationflags=subprocess.CREATE_NO_WINDOW)
    if proc.returncode:
        raise RuntimeError(proc.stdout + proc.stderr)
    return json.loads(proc.stdout)


def replace(value, digest=None):
    raw = serial(value)
    fixture('setrow', envelope=raw, hash=digest or hashlib.sha256(raw.encode()).hexdigest())


class InjectedFailure(Exception):
    pass


def run(evidence, *, restore_probe=False):
    opener = session('task2a')
    path = '/local/revisioningest/student.php?id={}&attempt=0'.format(binding['identity']['course_module_id'])
    snapshot = fixture('snapshot')
    backup = ROOT / 'runtime' / f'student-state-backup-{evidence.run_id}.json'
    with backup.open('x', encoding='utf-8') as handle:
        json.dump(snapshot, handle)
    _, rules = source_rules('a1')
    expected_rows = sorted(rule['rule_name'] for rule in rules)

    def page():
        return get(opener, path)[1]

    def hidden(name, message):
        body = page()
        assert message in body and 'data-rule=' not in body and 'Source code measurements' not in body
        evidence.record(name, message=message, rule_rows=0, metrics_visible=False)
        return body

    def restore():
        if fixture('snapshot') != snapshot:
            fixture('restore', snapshot=snapshot)
        after = fixture('snapshot')
        evidence.report['restoration'] = {
            'exact': after == snapshot,
            'before_sha256': hashlib.sha256(serial(snapshot).encode()).hexdigest(),
            'after_sha256': hashlib.sha256(serial(after).encode()).hexdigest(),
        }
        assert after == snapshot, 'Synthetic fixture differs after restoration'

    try:
        fixture('timestamp', value=snapshot['modified'] + 1)
        if restore_probe:
            assert fixture('snapshot')['modified'] == snapshot['modified'] + 1
            raise InjectedFailure('Deliberate failure after changing the synthetic timestamp')
        stale = hidden('changed submission timestamp hides details', 'out of date')
        evidence.capture('stale_timestamp', stale)
        fixture('timestamp', value=snapshot['modified'])
        fixture('mutatefile')
        changed = fixture('snapshot')
        assert changed['modified'] == snapshot['modified'] and changed['bytes'] != snapshot['bytes']
        stale = hidden('changed file bytes hide details with original timestamp', 'out of date')
        evidence.capture('stale_content', stale)
        restore()
        value = json.loads(snapshot['row']['envelope'])
        replace(value, digest='0' * 64)
        hidden('corrupted stored envelope hidden', 'cannot currently be verified')
        restore()
        value['identity']['user_id'] = 0
        replace(value)
        hidden('missing matching record has an empty state', 'No feedback is available')
        restore()
        base = json.loads(snapshot['row']['envelope'])
        for label, conflict in [('state_duplicate', False), ('state_conflict', True)]:
            variant = copy.deepcopy(base)
            newkey = hashlib.sha256((evidence.run_id + ':' + label).encode()).hexdigest()
            assert fixture('count', key=newkey)['count'] == 0
            variant['result_id'] = newkey
            if conflict:
                variant['result']['metrics']['code_lines'] += 1
            try:
                fixture('insertrow', newkey=newkey, envelope=serial(variant))
                assert fixture('count', key=newkey)['count'] == 1
                if conflict:
                    hidden('conflicting matching results hidden', 'cannot currently be verified')
                else:
                    text = page()
                    observed = sorted(Page(text).rules)
                    assert 'Feedback available' in text and observed == expected_rows
                    evidence.record('equivalent duplicate preserves exact row multiplicity', visible_rules=observed,
                                    expected_count=len(expected_rows), observed_count=len(observed))
            finally:
                remaining = fixture('cleanupkey', key=newkey, run_id=evidence.run_id, label=label)['count']
                evidence.report.setdefault('temporary_rows_after_cleanup', {})[label] = remaining
                assert remaining == 0
        value = copy.deepcopy(base)
        group = next(v for v in value['result']['student_display']['topic_results'].values() if v)
        item = group[0]
        item['result'] = 'N/A'
        value['result']['rules'][item['rule_name']] = 'N/A'
        item['feedback'] = 'FAIL-GUIDANCE-MUST-NOT-APPEAR'
        item['description'] = '<script>student-test-xss</script>'
        replace(value)
        text = page()
        rule_text = ' '.join(Page(text).rule_text[item['rule_name']])
        assert 'Not assessed' in rule_text and 'reason was not supplied' in rule_text
        assert 'FAIL-GUIDANCE-MUST-NOT-APPEAR' not in text
        assert '&lt;script&gt;student-test-xss&lt;/script&gt;' in text and '<script>student-test-xss</script>' not in text
        evidence.record('N/A stays unresolved and injected markup is escaped', rule=item['rule_name'])
        restore()
        fixture('workflow', value=1)
        hidden('unreleased marking workflow hides feedback', 'Feedback is not available yet')
    finally:
        restore()

    assert sorted(Page(page()).rules) == expected_rows
    evidence.record('synthetic file, row and workflow restored exactly', visible_rows=len(expected_rows))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--restore-probe', action='store_true')
    options = parser.parse_args()
    lock = ROOT / 'runtime/student-states.active'
    with lock.open('x', encoding='utf-8') as handle:
        handle.write(str(os.getpid()))
    try:
        with StudentEvidence('test_student_states') as evidence:
            if options.restore_probe:
                evidence.report['command'] += ' --restore-probe'
                try:
                    run(evidence, restore_probe=True)
                except InjectedFailure as error:
                    assert evidence.report['restoration']['exact']
                    evidence.record('injected failure restored the fixture exactly', injected_failure=str(error))
                else:
                    raise AssertionError('Expected an injected fixture failure')
            else:
                run(evidence)
    finally:
        lock.unlink()
