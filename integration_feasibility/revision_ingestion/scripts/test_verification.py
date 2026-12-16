"""Deterministic verification of the isolated synthetic site. No Moodle core changes.

Run: python -B scripts/test_verification.py
Requires the copied PostgreSQL instance on 127.0.0.1:55433. Starts and stops its own
two PHP workers on loopback :8082/:8083, with Moodle's configured Host header.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.error import HTTPError
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler

from connector import ROOT, RUNS, TASK2, envelope


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def digest(raw):
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def serialize(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'))


def wait_for(predicate, description, seconds=8):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        value = predicate()
        if value:
            return value
        time.sleep(0.02)
    raise AssertionError('Timed out: ' + description)


class Verification:
    def __init__(self):
        self.run_id = uuid.uuid4().hex
        self.runtime = ROOT / 'runtime'
        self.work = self.runtime / 'verification' / self.run_id
        self.work.mkdir(parents=True)
        self.sync = self.work / 'sync'
        self.sync.mkdir()
        self.env = dict(os.environ, REVISION_MOODLE_ROOT=str(self.runtime / 'moodle'),
                        TASK2_DATAROOT=str(self.runtime / 'moodledata'), TASK2_DB_HOST='127.0.0.1',
                        TASK2_DB_PORT='55433', REVISION_INGEST_TEST_DIR=str(self.sync))
        credentials = json.loads((self.runtime / 'credentials.json').read_text(encoding='utf-8'))
        self.env['TASK2_DB_PASSWORD'] = credentials['database']
        self.php = TASK2 / 'runtime/php/php.exe'
        self.ini = TASK2 / 'runtime/php/php.ini'
        self.installed = self.runtime / 'moodle/public/local/revisioningest'
        self.external = self.installed / 'classes/external.php'
        self.canonical = None
        self.workers = []
        self.logs = []
        self.report = {'run_id': self.run_id, 'started_at_utc': datetime.now(timezone.utc).isoformat(),
                       'command': 'python -B scripts/test_verification.py', 'python': sys.version.split()[0],
                       'checks': {}, 'boundary_checks': {}, 'failures': []}
        self.output = RUNS / f'verification-{self.run_id}' / 'results.json'
        self.backup = None

    def php_command(self, script):
        return [str(self.php), '-c', str(self.ini), '-d', 'opcache.enable_cli=0', str(script)]

    def cli(self, action, *, student=False, **fields):
        script = 'student_fixture.php' if student else 'verification_fixture.php'
        result = subprocess.run(self.php_command(ROOT / 'scripts' / script),
                                input=json.dumps(dict(action=action, **fields)), text=True,
                                encoding='utf-8', capture_output=True, env=self.env, timeout=30,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        if result.returncode:
            raise RuntimeError('Fixture CLI failed: ' + result.stdout + result.stderr)
        return json.loads(result.stdout)

    def record(self, name, **details):
        self.report['checks'][name] = dict(passed=True, **details)
        self.save()
        print('PASS ' + name, flush=True)

    def save(self):
        self.output.parent.mkdir(parents=True, exist_ok=True)
        self.output.write_text(json.dumps(self.report, indent=2) + '\n', encoding='utf-8')

    def request(self, function, *, token=None, worker=0, **fields):
        token = token or self.token
        data = urlencode(dict(wstoken=token, moodlewsrestformat='json', wsfunction=function, **fields)).encode()
        request = Request(f'http://127.0.0.1:{8082 + worker}/webservice/rest/server.php', data=data,
                          headers={'Host': 'localhost:8081'})
        try:
            with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=45) as response:
                raw_response = response.read().decode('utf-8')
                try:
                    body = json.loads(raw_response)
                except json.JSONDecodeError as error:
                    raise AssertionError(f'Non-JSON HTTP {response.status}: {raw_response[:500]}') from error
                return {'http_status': response.status, 'body': body}
        except HTTPError as error:
            return {'http_status': error.code, 'body': {'unexpected_http_status': error.code,
                                                       'location': error.headers.get('Location')}}

    def put(self, raw, **options):
        options.setdefault('payloadsha256', digest(raw))
        return self.request('local_revisioningest_put', envelope=raw, **options)

    def verify(self, raw, **options):
        return self.request('local_revisioningest_verify', resultkey=json.loads(raw)['result_id'], **options)

    def fresh(self, label):
        value = json.loads(envelope('a1_main'))
        value['result_id'] = digest(self.run_id + ':' + label)
        raw = serialize(value)
        assert self.row(raw)['count'] == 0
        return raw

    def row(self, raw):
        return self.cli('row', resultkey=json.loads(raw)['result_id'])

    def consistent_row(self, raw):
        rows = self.row(raw)
        assert rows['count'] == 1, rows
        row = rows['rows'][0]
        assert row['envelope'] == raw and row['payloadhash'] == digest(raw), row
        return {'count': 1, 'payloadhash': row['payloadhash'], 'exact_envelope': True,
                'resultkey': row['resultkey'], 'cmid': row['cmid']}

    @staticmethod
    def rejected(response, code='invalidparameter'):
        assert response['http_status'] == 200 and response['body'].get('errorcode') == code, response

    @staticmethod
    def readback_summary(response, raw):
        return {'http_status': response['http_status'], 'status': response['body']['status'],
                'exact_envelope': response['body']['envelope'] == raw,
                'envelope_sha256': digest(response['body']['envelope'])}

    def setup(self):
        # Copy only this prototype's plugin into its own runtime. No core/source edits.
        shutil.copytree(ROOT / 'plugin', self.installed, dirs_exist_ok=True)
        for script in [self.runtime / 'moodle/admin/cli/upgrade.php', ROOT / 'scripts/setup_service.php']:
            cmd = self.php_command(script)
            if script.name == 'upgrade.php':
                cmd.append('--non-interactive')
            result = subprocess.run(cmd, env=self.env, text=True, encoding='utf-8', capture_output=True,
                                    timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
            assert result.returncode == 0, result.stdout + result.stderr
            (self.work / (script.stem + '.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
        self.token = (self.runtime / 'token.txt').read_text().strip()
        self.report['environment'] = self.cli('environment')
        self.canonical = self.external.read_bytes()
        source = self.canonical.decode('utf-8')
        hook = (ROOT / 'scripts/verification_barrier.php').as_posix().replace("'", "\\'")
        anchors = {
            "        $factory = \\core\\lock\\lock_config::get_lock_factory('local_revisioningest');":
                f"        require_once('{hook}');\n        \\revisioningest_test_barrier('validated', $e);\n",
            "        $lock = $factory->get_lock($e['result_id'], 10);":
                "        \\revisioningest_test_barrier('attempting', $e);\n",
            "            $old = $DB->get_record('local_revisioningest_result', ['resultkey' => $e['result_id']]);":
                "            \\revisioningest_test_barrier('locked', $e);\n",
        }
        for anchor, addition in anchors.items():
            assert source.count(anchor) == 1, 'Instrumentation anchor changed: ' + anchor
            source = source.replace(anchor, addition + anchor)
        self.external.write_bytes(source.encode('utf-8'))
        self.report['instrumentation'] = {'canonical_sha256': hashlib.sha256(self.canonical).hexdigest(),
                                          'instrumented_sha256': digest(source),
                                          'only_runtime_plugin_changed': True,
                                          'phases': ['validated before lock', 'attempting lock', 'locked before row lookup/store']}
        for port in [8082, 8083]:
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', port))  # Refuse to interfere with an existing listener.
            log = (self.work / f'php-{port}.log').open('w', encoding='utf-8')
            self.logs.append(log)
            cmd = [str(self.php), '-c', str(self.ini), '-d', 'opcache.enable=0', '-S',
                   f'127.0.0.1:{port}', '-t', str(self.runtime / 'moodle/public'),
                   str(ROOT / 'scripts/verification_router.php')]
            worker = subprocess.Popen(cmd, env=self.env, stdout=log, stderr=log,
                                      creationflags=subprocess.CREATE_NO_WINDOW)
            self.workers.append(worker)
            def ready():
                assert worker.poll() is None, 'PHP worker exited'
                try:
                    with socket.create_connection(('127.0.0.1', port), timeout=0.1):
                        return True
                except OSError:
                    return False
            wait_for(ready, 'PHP worker readiness')
        self.report['workers'] = [{'pid': proc.pid, 'port': 8082 + n} for n, proc in enumerate(self.workers)]
        self.backup = self.cli('snapshot')
        (self.work / 'fixture-backup.json').write_text(json.dumps(self.backup, indent=2), encoding='utf-8')

    def control(self, case, raw):
        folder = self.sync / case
        folder.mkdir()
        temporary = self.sync / 'control.tmp'
        temporary.write_text(json.dumps({'case': case, 'result_id': json.loads(raw)['result_id']}), encoding='utf-8')
        temporary.replace(self.sync / 'control.json')
        return folder

    @staticmethod
    def markers(folder, phase):
        return [json.loads(p.read_text(encoding='utf-8')) for p in sorted(folder.glob(phase + '-*.json'))]

    def simultaneous(self, case, conflict=False):
        raw = self.fresh(case)
        other = raw
        if conflict:
            changed = json.loads(raw)
            changed['result']['metrics']['code_lines'] = 999999
            other = serialize(changed)
        folder = self.control(case, raw)
        start = threading.Barrier(3)
        def send(value, index):
            start.wait(timeout=10)
            return self.put(value, worker=index)
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(send, value, n) for n, value in enumerate([raw, other])]
            try:
                start.wait(timeout=10)
                def both_validated():
                    for future in futures:
                        if future.done():
                            raise AssertionError('Request ended before validation barrier: ' + repr(future.result()))
                    markers = self.markers(folder, 'validated')
                    return markers if len(markers) == 2 else None
                validated = wait_for(both_validated, 'both HTTP requests validated', seconds=20)
                assert {m['php_pid'] for m in validated} == {p.pid for p in self.workers}, validated
                assert self.row(raw)['count'] == 0
                (folder / 'release-validation').touch()
                locked = wait_for(lambda: self.markers(folder, 'locked'), 'first result lock')
                attempted = wait_for(lambda: self.markers(folder, 'attempting') if len(self.markers(folder, 'attempting')) == 2 else None,
                                     'both result lock attempts')
                first = locked[0]
                blocked = next(m for m in attempted if m['php_pid'] != first['php_pid'])
                def contending():
                    activity = self.cli('activity', pids=[blocked['database_pid']])
                    return activity if activity and 'pg_try_advisory_lock' in activity[0]['query'] else None
                activity = wait_for(contending, 'second backend actually attempting PostgreSQL advisory lock', seconds=5)
                assert len(self.markers(folder, 'locked')) == 1
                assert self.row(raw)['count'] == 0 and not any(f.done() for f in futures)
            finally:
                (folder / 'release-validation').touch()
                (folder / 'release-store').touch()
            responses = [future.result(timeout=30) for future in futures]
        statuses = [r['body'].get('status') for r in responses]
        if conflict:
            assert statuses.count('stored') == 1, responses
            winner = statuses.index('stored')
            self.rejected(responses[1 - winner])
            expected = [raw, other][winner]
        else:
            assert sorted(statuses) == ['existing', 'stored'], responses
            expected = raw
        summary = self.consistent_row(expected)
        readback = self.verify(expected)
        assert readback['body'] == {'status': 'current', 'envelope': expected}, readback
        self.record(case, responses=responses, validated=validated, attempting=attempted,
                    first_lock=first, blocked_backend_activity=activity, row=summary,
                    readback=self.readback_summary(readback, expected))

    def race(self):
        raw = self.fresh('revision_race')
        folder = self.control('revision_race', raw)
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(self.put, raw)
            try:
                validated = wait_for(lambda: self.markers(folder, 'validated'), 'race request revision validation', seconds=20)
                assert self.row(raw)['count'] == 0
                (folder / 'release-validation').touch()
                locked = wait_for(lambda: self.markers(folder, 'locked'), 'race request lock')
                # The independent CLI submission writer never takes the plugin result lock.
                changed = self.cli('mutate', snapshot=self.backup, change_timestamp=True)
                assert int(changed['submission']['timemodified']) == int(self.backup['submission']['timemodified']) + 1
                assert changed['files'][0]['sha256'] != self.backup['files'][0]['sha256']
                assert self.row(raw)['count'] == 0 and not future.done()
                (folder / 'release-store').touch()
                response = future.result(timeout=30)
                assert response['body']['status'] == 'stored', response
                row = self.consistent_row(raw)
                stale = self.verify(raw)
                assert stale['body'] == {'status': 'stale', 'envelope': raw}, stale
            finally:
                (folder / 'release-validation').touch()
                (folder / 'release-store').touch()
                restored = self.cli('restore', snapshot=self.backup)
                assert restored == self.backup
        current = self.verify(raw)
        assert current['body'] == {'status': 'current', 'envelope': raw}, current
        self.record('revision_race', validated=validated, lock=locked, put=response, row=row,
                    before_timestamp=self.backup['submission']['timemodified'], changed_timestamp=changed['submission']['timemodified'],
                    before_file_sha256=self.backup['files'][0]['sha256'], changed_file_sha256=changed['files'][0]['sha256'],
                    readback_while_changed=self.readback_summary(stale, raw), restored_exact_snapshot=True,
                    readback_after_restore=self.readback_summary(current, raw),
                    conclusion='Old validated envelope is stored after an independent submission change; readback detects stale. No atomic submission protection.')

    def access(self):
        raw = self.fresh('access')
        admin = (self.runtime / 'admin-token.txt').read_text().strip()
        saved = self.put(raw, token=admin)
        assert saved['body']['status'] == 'stored', saved
        verified = self.verify(raw, token=admin)
        assert verified['body'] == {'status': 'current', 'envelope': raw}, verified
        self.record('administrator_access', put=saved, readback=self.readback_summary(verified, raw))
        for principal in ['student', 'outsider']:
            denied_token = (self.runtime / (principal + '-token.txt')).read_text().strip()
            candidate = self.fresh('access_' + principal)
            denied_put = self.put(candidate, token=denied_token)
            denied_get = self.verify(raw, token=denied_token)
            for response in [denied_put, denied_get]:
                assert response['http_status'] == 200 and response['body'].get('errorcode') in ['nopermissions', 'requireloginerror'], response
            assert self.row(candidate)['count'] == 0
            self.record(principal + '_denied_both_functions', put=denied_put, readback=denied_get, rows_created=0)

    def live_content(self):
        raw = self.fresh('live_content_saved')
        assert self.put(raw)['body']['status'] == 'stored'
        new = self.fresh('live_content_new')
        try:
            changed = self.cli('mutate', snapshot=self.backup, change_timestamp=False)
            assert changed['submission'] == self.backup['submission']
            assert changed['files'][0]['sha256'] != self.backup['files'][0]['sha256']
            denied = self.put(new)
            self.rejected(denied)
            assert self.row(new)['count'] == 0
            stale = self.verify(raw)
            assert stale['body'] == {'status': 'stale', 'envelope': raw}, stale
        finally:
            restored = self.cli('restore', snapshot=self.backup)
            assert restored == self.backup
        current = self.verify(raw)
        assert current['body'] == {'status': 'current', 'envelope': raw}, current
        saved = self.put(new)
        assert saved['body']['status'] == 'stored', saved
        assert self.verify(new)['body'] == {'status': 'current', 'envelope': new}
        self.record('live_file_content', submission_timestamp_unchanged=True,
                    original_file_sha256=self.backup['files'][0]['sha256'], changed_file_sha256=changed['files'][0]['sha256'],
                    ingestion_while_changed=denied, rows_for_rejected_delivery=0,
                    readback_while_changed=self.readback_summary(stale, raw), restored_exact_snapshot=True,
                    readback_after_restore=self.readback_summary(current, raw), ingestion_after_restore=saved)

    def integrity(self):
        raw = self.fresh('corruption')
        changed = json.loads(raw)
        changed['result']['metrics']['code_lines'] = 999999
        corrupted = serialize(changed)
        denied = self.put(corrupted, payloadsha256=digest(raw))
        self.rejected(denied)
        assert self.row(raw)['count'] == 0
        saved = self.put(raw)
        assert saved['body']['status'] == 'stored', saved
        current = self.verify(raw)
        assert current['body'] == {'status': 'current', 'envelope': raw}, current
        self.record('first_delivery_corruption_detected', original_digest=digest(raw), corrupted_digest=digest(corrupted),
                    corrupt_delivery=denied, rows_after_rejection=0, correct_delivery=saved,
                    row=self.consistent_row(raw), readback=self.readback_summary(current, raw))
        for label, fields in [('missing_digest', {}), ('malformed_digest', {'payloadsha256': 'G' * 64}),
                              ('incorrect_digest', {'payloadsha256': '0' * 64})]:
            value = self.fresh(label)
            denied = self.request('local_revisioningest_put', envelope=value, **fields)
            self.rejected(denied)
            assert self.row(value)['count'] == 0
            self.record(label, response=denied, rows_created=0)
        # A producer can alter a result and compute its matching unkeyed digest.
        # This test explicitly prevents claiming that transport integrity implies truth.
        dishonest = json.loads(self.fresh('recomputed_digest'))
        dishonest['result']['metrics']['code_lines'] = 999999
        dishonest = serialize(dishonest)
        saved = self.put(dishonest)
        assert saved['body']['status'] == 'stored', saved
        current = self.verify(dishonest)
        assert current['body'] == {'status': 'current', 'envelope': dishonest}, current
        self.record('recomputed_digest_cannot_prove_truth', put=saved, row=self.consistent_row(dishonest),
                    readback=self.readback_summary(current, dishonest), fabricated_code_lines=999999)

    def boundaries(self):
        # These fresh, single-variable probes use the separate synthetic student course.
        manifest_path = self.runtime / 'student-manifest.json'
        bindings = json.loads(manifest_path.read_text(encoding='utf-8'))['bindings']
        base = json.loads(envelope('a1_main', manifest_path))
        cases = [
            ('user', ('identity', 'user_id'), bindings['b1_main']['identity']['user_id'], {'revision': 'stale'}),
            ('assignment', ('identity', 'assignment_id'), bindings['a1_other']['identity']['assignment_id'], {'revision': 'stale'}),
            ('submission', ('identity', 'submission_id'), bindings['b1_main']['identity']['submission_id'], {'revision': 'stale'}),
            ('attempt', ('identity', 'attempt_number'), bindings['a2_main']['identity']['attempt_number'], {'revision': 'stale'}),
            ('timestamp', ('identity', 'modified_at'), base['identity']['modified_at'] + 1, {'revision': 'stale'}),
            ('configuration', ('result', 'configuration_sha256'), '0' * 64, {'decoder_error': 'Incompatible or invalid result'}),
            ('schema', ('schema_version',), 2, {'decoder_error': 'Invalid envelope'}),
            ('outcome', ('result', 'rules', next(iter(base['result']['rules']))), 'unknown', {'decoder_error': 'Invalid outcome'}),
            ('content', ('content_hash',), '0' * 64, {'revision': 'stale'}),
            ('malformed_json', (), None, {'decoder_error': 'Invalid JSON'}),
        ]
        for label, path, value, expected in cases:
            label = 'boundary_' + label
            key = digest(self.run_id + ':' + label)
            control = dict(base, result_id=key)
            raw = serialize(control)
            changed = copy.deepcopy(control)
            if path:
                parent = changed
                for part in path[:-1]:
                    parent = parent[part]
                parent[path[-1]] = value
            if label == 'boundary_content':
                # The same claimed source hash appears twice in the envelope contract.
                changed['result']['content_hash'] = value
            candidate = serialize(changed) if path else raw[:-1]
            details = {'resultkey': key, 'field': '.'.join(path) or 'JSON closing brace', 'replacement': value,
                       'candidate_sha256': digest(candidate), 'expected_probe': expected}
            self.report['boundary_checks'][label] = details
            details['rows_before'] = self.cli('count', student=True, key=key)['count']
            assert details['rows_before'] == 0
            try:
                details['probe'] = self.cli('probe', student=True, key=key, envelope=candidate)
                assert details['probe'] == expected, details
                details['response'] = self.put(candidate)
                details['rows_after_rejection'] = self.cli('count', student=True, key=key)['count']
                self.rejected(details['response'])
                assert details['rows_after_rejection'] == 0, details
                details['control_probe'] = self.cli('probe', student=True, key=key, envelope=raw)
                assert details['control_probe'] == {'revision': 'current'}, details
                details['control_put'] = self.put(raw)
                assert details['control_put']['body'] == {'resultkey': key, 'status': 'stored'}, details
                readback = self.verify(raw)
                assert readback['body'] == {'status': 'current', 'envelope': raw}
                details['control_readback'] = self.readback_summary(readback, raw)
                details['control_row'] = self.consistent_row(raw)
            finally:
                details['rows_after_cleanup'] = self.cli('cleanupkey', student=True, key=key,
                                                         run_id=self.run_id, label=label)['count']
                assert details['rows_after_cleanup'] == 0, details
            details['passed'] = True
            self.save()
            print('PASS ' + label, flush=True)

    def cleanup(self):
        # Release only our own gates/processes, including after a failed assertion.
        for directory in self.sync.iterdir():
            if directory.is_dir():
                (directory / 'release-validation').touch()
                (directory / 'release-store').touch()
        for worker in self.workers:
            if worker.poll() is None:
                worker.terminate()
                worker.wait(timeout=10)
        for log in self.logs:
            log.close()
        self.report['workers_stopped'] = all(p.poll() is not None for p in self.workers)
        try:
            if self.backup is not None:
                if self.cli('snapshot') != self.backup:
                    assert self.cli('restore', snapshot=self.backup) == self.backup
                self.report['fixture_restored_exactly'] = self.cli('snapshot') == self.backup
        finally:
            if self.canonical is not None:
                self.external.write_bytes(self.canonical)
                assert self.external.read_bytes() == (ROOT / 'plugin/classes/external.php').read_bytes()
                self.report['runtime_instrumentation_removed'] = True

    def run(self):
        try:
            self.setup()
            self.simultaneous('concurrent_identical')
            self.simultaneous('concurrent_conflicting', conflict=True)
            self.race()
            self.access()
            self.live_content()
            self.integrity()
            self.boundaries()
        except BaseException:
            self.report['failures'].append(traceback.format_exc())
            raise
        finally:
            try:
                self.cleanup()
            except BaseException:
                self.report['failures'].append('Cleanup failure: ' + traceback.format_exc())
                raise
            finally:
                self.report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
                self.save()
                print('Evidence: ' + str(self.output), flush=True)


if __name__ == '__main__':
    # Prevent two verification runs from instrumenting/restoring the same runtime.
    active = ROOT / 'runtime/verification.active'
    with active.open('x', encoding='utf-8') as lock:
        lock.write(str(os.getpid()))
    try:
        Verification().run()
    finally:
        active.unlink()
