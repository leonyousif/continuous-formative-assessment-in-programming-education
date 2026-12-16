"""Historical attempts, live content changes, source fidelity and retry evidence."""
from copy import deepcopy
from datetime import datetime, timezone
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import subprocess
import sys

from connector import ROOT, run_dir, Moodle, RemoteError, Rejected, load_json, make_envelope, publish, attempt_record, feedback_text, render_feedback


class FeedbackParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.items, self.row = [], [], []
        self.tag, self.buffer = None, []

    def handle_starttag(self, tag, attrs):
        if tag == 'tr':
            self.row = []
        if tag in {'td', 'li'}:
            self.tag, self.buffer = tag, []

    def handle_data(self, data):
        if self.tag:
            self.buffer.append(data)

    def handle_endtag(self, tag):
        if tag == self.tag:
            text = ''.join(self.buffer)
            if tag == 'td': self.row.append(text)
            else: self.items.append(text)
            self.tag = None
        if tag == 'tr' and self.row:
            self.rows.append(self.row)


def php_state(action, *arguments):
    php = ROOT / 'runtime/php/php.exe'
    env = os.environ.copy()
    credentials = load_json(ROOT / 'runtime/credentials.json')
    env.update(TASK2_RUN_ID=run_dir().name, TASK2_MOODLE_ROOT=str(ROOT / 'runtime/moodle'), TASK2_DATAROOT=str(ROOT / 'runtime/moodledata'),
               TASK2_DB_HOST='127.0.0.1', TASK2_DB_PORT='55432', TASK2_DB_PASSWORD=credentials['database'])
    process = subprocess.run([str(php), '-c', str(ROOT / 'runtime/php/php.ini'), str(ROOT / 'scripts/state.php'), action, *arguments],
                             env=env, text=True, capture_output=True, timeout=60)
    if process.returncode:
        raise RuntimeError(f'Controlled Moodle state action failed: {action}: {process.stderr.strip()} {process.stdout.strip()}')
    return json.loads(process.stdout)


def check_fidelity(client, manifest, key, state):
    envelope = make_envelope(manifest, key, state)
    _, reference = render_feedback(envelope)
    _, feedback = attempt_record(client.status(envelope['identity']), envelope['identity'])
    texts = [text for text in feedback_text(feedback) if reference in text]
    assert len(texts) == 1, 'Expected exactly one feedback record for the specified attempt'
    parser = FeedbackParser()
    parser.feed(texts[0])
    result = envelope['result']
    displayed = {row[0]: row for row in parser.rows}
    expected = [rule for group in result['student_display']['topic_results'].values() for rule in group]
    expected += result['student_display']['pdps_results'] + result['student_display']['out_of_scope_results']
    assert set(displayed) == {rule['rule_name'] for rule in expected}, 'Displayed rule set changed'
    for rule in expected:
        name = rule['rule_name']
        assert displayed[name][1] == result['rules'][name], name + ' outcome changed'
        lines = result['matches'].get(name, []) or [item['line'] for item in result['violations'].get(name, []) if 'line' in item]
        actual_lines = [int(number.strip()) for number in displayed[name][2].split(',') if number.strip()]
        assert actual_lines == lines, name + ' line evidence changed'
        if rule['result'] != 'N/A':
            assert displayed[name][3] == rule.get('feedback', ''), name + ' guidance changed'
    if state == 'available':
        metrics = dict(item.split(': ', 1) for item in parser.items)
        assert metrics == {key: str(value) for key, value in result['metrics'].items()}, 'Metric values changed'
    return {'binding': key, 'rules_reconciled': len(expected), 'metrics_reconciled': len(result['metrics']) if state == 'available' else 0}


def main():
    manifest = load_json(ROOT / 'runtime/manifest.json')
    tokens = load_json(ROOT / 'runtime/tokens.json')
    client = Moodle(tokens['connector'])
    cases = []
    latest = ROOT / 'runtime/last-extended-results.json'
    if '--retry-failed' in sys.argv and not latest.is_file():
        raise SystemExit('No prior report for this runtime. Run the initial experiment first.')
    prior = load_json(latest) if '--retry-failed' in sys.argv else None
    retry_names = {item['case'] for item in prior['cases'] if item['outcome'] == 'fail'} if prior else None

    def case(name, action):
        if retry_names is not None and name not in retry_names:
            return
        try:
            detail = action()
            cases.append({'case': name, 'outcome': 'pass', 'detail': detail})
            print('PASS ' + name, flush=True)
        except Exception as exc:
            cases.append({'case': name, 'outcome': 'fail', 'error_type': type(exc).__name__, 'detail': str(exc)})
            print(f'FAIL {name}: {type(exc).__name__}: {exc}', flush=True)

    for key, state in [('a1_main', 'available'), ('b1_main', 'available'), ('a1_other', 'available'), ('invalid_other', 'error')]:
        case('source_fidelity_' + key, lambda key=key, state=state: check_fidelity(client, manifest, key, state))

    def student_write_denied():
        try:
            Moodle(tokens['a']).call('mod_assign_save_grade', assignmentid=manifest['bindings']['a1_main']['identity']['assignment_id'],
                userid=manifest['users']['a']['id'], grade=-1, attemptnumber=0, addattempt=False, workflowstate='', applytoall=False,
                plugindata={'assignfeedbackcomments_editor': {'text': 'Unauthorized test write', 'format': 1}})
        except RemoteError as exc:
            return str(exc)
        raise AssertionError('Student unexpectedly saved feedback')
    case('student_cannot_write_feedback', student_write_denied)

    case('reopen_A_and_submit_revision_2', lambda: php_state('advance_a'))
    manifest = load_json(ROOT / 'runtime/manifest.json')
    for state in ('waiting', 'processing'):
        case('new_attempt_' + state, lambda state=state: publish(client, make_envelope(manifest, 'a2_main', state), manifest))

    class LostObservation(Moodle):
        def call(self, function, **fields):
            response = super().call(function, **fields)
            if function == 'mod_assign_save_grade':
                raise RemoteError('Injected lost client observation after Moodle acknowledged the write')
            return response

    def interrupted_delivery():
        envelope = make_envelope(manifest, 'a2_main', 'available')
        try:
            publish(LostObservation(tokens['connector']), envelope, manifest)
        except RemoteError as exc:
            assert 'Injected lost client observation' in str(exc)
        else:
            raise AssertionError('The fault injection did not occur; use a fresh test course for this scenario')
        retry = publish(client, envelope, manifest)
        assert retry['idempotent'], 'Retry did not recognize the already-stored feedback'
        return {'fault_injection': 'client observation lost after acknowledged save', 'retry': retry}
    case('lost_observation_then_idempotent_retry', interrupted_delivery)
    case('new_attempt_source_fidelity', lambda: check_fidelity(client, manifest, 'a2_main', 'available'))
    case('old_attempt_history_source_fidelity', lambda: check_fidelity(client, manifest, 'a1_main', 'available'))
    case('other_assignment_unchanged', lambda: check_fidelity(client, manifest, 'a1_other', 'available'))

    def changed_content_rejected():
        identity = manifest['bindings']['b1_main']['identity']
        _, before_feedback = attempt_record(client.status(identity), identity)
        before_text = feedback_text(before_feedback)
        observed = php_state('revise_b')
        adjusted = deepcopy(manifest)
        # Match live revision metadata so the content-hash guard is tested independently.
        adjusted['bindings']['b1_main']['identity']['modified_at'] = observed['modified_at']
        try:
            publish(client, make_envelope(adjusted, 'b1_main', 'available'), adjusted)
        except Rejected as exc:
            assert 'content hash' in str(exc)
            _, after_feedback = attempt_record(client.status(identity), identity)
            assert feedback_text(after_feedback) == before_text, 'Rejected transfer changed feedback'
            return {'reason': str(exc), 'same_attempt': observed['attempt'], 'feedback_unchanged': True}
        finally:
            php_state('restore_b')
        raise AssertionError('Changed source content was accepted')
    case('same_attempt_content_change_rejected', changed_content_rejected)
    manifest = load_json(ROOT / 'runtime/manifest.json')
    case('restored_content_accepts_original_result', lambda: publish(client, make_envelope(manifest, 'b1_main', 'available'), manifest))
    case('restored_content_source_fidelity', lambda: check_fidelity(client, manifest, 'b1_main', 'available'))
    case('final_database_snapshot', lambda: php_state('snapshot', 'final'))
    if prior:
        replacements = {item['case']: item for item in cases}
        cases = [replacements.get(item['case'], item) for item in prior['cases']]
    report = {'executed_at_utc': datetime.now(timezone.utc).isoformat(), 'cases': cases,
              'passed': sum(case['outcome'] == 'pass' for case in cases), 'failed': sum(case['outcome'] == 'fail' for case in cases)}
    data = json.dumps(report, indent=2)
    (run_dir() / 'extended-results.json').write_text(data, encoding='utf-8')
    latest.write_text(data, encoding='utf-8')
    print(f"Extended cases: {report['passed']} passed, {report['failed']} failed")
    return bool(report['failed'])


if __name__ == '__main__':
    sys.exit(main())
