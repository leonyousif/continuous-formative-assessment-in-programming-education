"""Run the bounded live connector/permission experiment after Moodle is seeded."""
from copy import deepcopy
from datetime import datetime, timezone
import json
import sys

from connector import ROOT, run_dir, Moodle, RemoteError, Rejected, load_json, make_envelope, publish, attempt_record, feedback_text, render_feedback


def main():
    manifest = load_json(ROOT / 'runtime/manifest.json')
    tokens = load_json(ROOT / 'runtime/tokens.json')
    service = Moodle(tokens['connector'])
    results = []

    def case(name, action):
        try:
            detail = action()
            results.append({'case': name, 'outcome': 'pass', 'detail': detail})
            print(f'PASS {name}', flush=True)
        except Exception as exc:
            # Never print request objects, token fields or URLs containing credentials.
            results.append({'case': name, 'outcome': 'fail', 'error_type': type(exc).__name__, 'detail': str(exc)})
            print(f'FAIL {name}: {type(exc).__name__}: {exc}', flush=True)

    def denied(client, identity):
        try:
            client.status(identity)
        except RemoteError as exc:
            return str(exc)
        raise AssertionError('Expected access denial')

    main_identity = manifest['bindings']['a1_main']['identity']
    second_identity = manifest['bindings']['b1_main']['identity']
    for state in ('waiting', 'processing', 'available'):
        case(f'publish_A_{state}', lambda state=state: publish(service, make_envelope(manifest, 'a1_main', state), manifest))
    for key, state in (('b1_main', 'available'), ('a1_other', 'available'), ('invalid_other', 'error')):
        case(f'publish_{key}_{state}', lambda key=key, state=state: publish(service, make_envelope(manifest, key, state), manifest))

    def unchanged_retry():
        result = publish(service, make_envelope(manifest, 'a1_main', 'available'), manifest)
        assert result['idempotent']
        return result
    case('same_delivery_is_idempotent', unchanged_retry)

    def own_feedback(key, identity, binding_key):
        response = Moodle(tokens[key]).status(identity)
        _, feedback = attempt_record(response, identity)
        _, reference = render_feedback(make_envelope(manifest, binding_key, 'available'))
        assert any(reference in text for text in feedback_text(feedback))
        return {'binding': binding_key, 'feedback_visible': True}
    case('student_A_own_feedback', lambda: own_feedback('a', main_identity, 'a1_main'))
    case('student_B_own_feedback', lambda: own_feedback('b', second_identity, 'b1_main'))
    case('teacher_A_feedback', lambda: own_feedback('teacher', main_identity, 'a1_main'))
    case('teacher_B_feedback', lambda: own_feedback('teacher', second_identity, 'b1_main'))
    case('student_A_denied_B', lambda: denied(Moodle(tokens['a']), second_identity))
    case('student_B_denied_A', lambda: denied(Moodle(tokens['b']), main_identity))
    case('unenrolled_user_denied', lambda: denied(Moodle(tokens['outsider']), main_identity))
    case('anonymous_denied', lambda: denied(Moodle(''), main_identity))

    def tamper(field):
        envelope = deepcopy(make_envelope(manifest, 'a1_main', 'available'))
        envelope['identity'][field] += 1
        try:
            publish(service, envelope, manifest)
        except Rejected as exc:
            return str(exc)
        raise AssertionError('Tampered binding was accepted')
    for field in ('user_id', 'assignment_id', 'attempt_number', 'modified_at'):
        case('reject_changed_' + field, lambda field=field: tamper(field))

    def live_revision_rejection():
        stale_manifest = deepcopy(manifest)
        stale_manifest['bindings']['a1_main']['identity']['modified_at'] -= 1
        try:
            publish(service, make_envelope(stale_manifest, 'a1_main', 'available'), stale_manifest)
        except Rejected as exc:
            assert 'revision' in str(exc)
            return str(exc)
        raise AssertionError('Live revision mismatch was accepted')
    case('reject_live_revision_mismatch', live_revision_rejection)

    report = {'executed_at_utc': datetime.now(timezone.utc).isoformat(), 'cases': results,
              'passed': sum(item['outcome'] == 'pass' for item in results),
              'failed': sum(item['outcome'] == 'fail' for item in results)}
    (run_dir() / 'live-results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f"Live cases: {report['passed']} passed, {report['failed']} failed")
    return bool(report['failed'])


if __name__ == '__main__':
    sys.exit(main())
