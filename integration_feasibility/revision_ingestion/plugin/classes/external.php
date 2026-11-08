<?php
namespace local_revisioningest;

defined('MOODLE_INTERNAL') || die();

use core_external\external_api;
use core_external\external_function_parameters;
use core_external\external_single_structure;
use core_external\external_value;

/** Local synthetic-data prototype. Submission writers do not share its result lock. */
class external extends external_api {
    private const CONFIG = '7aa86656ffcdde504d31e3f6c0d09e21e368917a5161cb116b5e3b55d22d0f53';
    private const COMMIT = '0f479da2b43830195d4d4ae4a805f75e48e636c9';

    public static function put_parameters() {
        return new external_function_parameters([
            'envelope' => new external_value(PARAM_RAW, 'JSON envelope'),
            'payloadsha256' => new external_value(PARAM_RAW, 'Producer-side SHA-256 of the exact UTF-8 envelope bytes'),
        ]);
    }
    public static function put_returns() {
        return new external_single_structure([
            'resultkey' => new external_value(PARAM_ALPHANUM, 'Result identifier'),
            'status' => new external_value(PARAM_ALPHA, 'stored or existing'),
        ]);
    }
    public static function verify_parameters() {
        return new external_function_parameters(['resultkey' => new external_value(PARAM_ALPHANUM, 'Result identifier')]);
    }
    public static function verify_returns() {
        return new external_single_structure([
            'status' => new external_value(PARAM_ALPHA, 'current, stale or unresolved'),
            'envelope' => new external_value(PARAM_RAW, 'Original envelope'),
        ]);
    }
    private static function fail($message) {
        throw new \invalid_parameter_exception($message);
    }
    public static function decode($raw) {
        try { $e = json_decode($raw, true, 512, JSON_THROW_ON_ERROR); }
        catch (\JsonException $ex) { self::fail('Invalid JSON'); }
        if (!is_array($e) || ($e['schema_version'] ?? null) !== 1 ||
                !preg_match('/^[a-f0-9]{64}$/D', $e['result_id'] ?? '') ||
                !in_array($e['state'] ?? null, ['available', 'error'], true) ||
                !is_array($e['identity'] ?? null) || !is_array($e['result'] ?? null)) {
            self::fail('Invalid envelope');
        }
        foreach (['course_id', 'course_module_id', 'assignment_id', 'user_id', 'submission_id', 'attempt_number', 'modified_at'] as $field) {
            if (!isset($e['identity'][$field]) || !is_int($e['identity'][$field]) || $e['identity'][$field] < 0) {
                self::fail('Invalid identity');
            }
        }
        $r = $e['result'];
        if (!preg_match('/^[a-f0-9]{64}$/D', $e['content_hash'] ?? '') ||
                ($r['content_hash'] ?? null) !== $e['content_hash'] ||
                ($r['configuration_sha256'] ?? null) !== self::CONFIG ||
                ($r['majordomo_version'] ?? null) !== '4.5.17' ||
                ($r['zita_version'] ?? null) !== 'v4.2.5' || ($r['zita_commit'] ?? null) !== self::COMMIT ||
                !is_array($r['rules'] ?? null) || !is_array($r['metrics'] ?? null) || !is_array($r['build_errors'] ?? null) ||
                !in_array($r['analysis_state'] ?? null, ['available', 'error'], true) ||
                $r['analysis_state'] !== $e['state'] || ($e['state'] === 'available' && count($r['build_errors']) > 0)) {
            self::fail('Incompatible or invalid result');
        }
        foreach ($r['rules'] as $outcome) {
            if (!in_array($outcome, ['pass', 'fail', 'N/A'], true)) { self::fail('Invalid outcome'); }
        }
        return $e;
    }
    private static function context_for($cmid) {
        $cm = get_coursemodule_from_id('assign', $cmid, 0, false, MUST_EXIST);
        $context = \context_module::instance($cm->id);
        self::validate_context($context);
        require_capability('local/revisioningest:exchange', $context);
        return [$cm, $context];
    }
    public static function put($envelope, $payloadsha256) {
        global $DB;
        $params = self::validate_parameters(self::put_parameters(), ['envelope' => $envelope, 'payloadsha256' => $payloadsha256]);
        $raw = $params['envelope'];
        $hash = hash('sha256', $raw);
        if (!preg_match('/^[a-f0-9]{64}$/D', $params['payloadsha256']) || !hash_equals($params['payloadsha256'], $hash)) {
            self::fail('Payload digest mismatch');
        }
        $e = self::decode($raw);
        [$cm, $context] = self::context_for($e['identity']['course_module_id']);
        if (revision::check($e, $cm, $context) !== 'current') { self::fail('Submission is stale or unverifiable'); }
        $factory = \core\lock\lock_config::get_lock_factory('local_revisioningest');
        $lock = $factory->get_lock($e['result_id'], 10);
        if (!$lock) { throw new \moodle_exception('locktimeout'); }
        try {
            $old = $DB->get_record('local_revisioningest_result', ['resultkey' => $e['result_id']]);
            if ($old) {
                if (!hash_equals($old->payloadhash, $hash) || !hash_equals($old->envelope, $raw)) { self::fail('Conflicting result identifier'); }
                return ['resultkey' => $e['result_id'], 'status' => 'existing'];
            }
            $transaction = $DB->start_delegated_transaction();
            $DB->insert_record('local_revisioningest_result', (object)[
                'resultkey' => $e['result_id'], 'cmid' => $cm->id, 'envelope' => $raw,
                'payloadhash' => $hash, 'timecreated' => time(),
            ]);
            $transaction->allow_commit();
            return ['resultkey' => $e['result_id'], 'status' => 'stored'];
        } finally { $lock->release(); }
    }
    public static function verify($resultkey) {
        global $DB;
        $p = self::validate_parameters(self::verify_parameters(), ['resultkey' => $resultkey]);
        if (!preg_match('/^[a-f0-9]{64}$/D', $p['resultkey'])) { self::fail('Invalid identifier'); }
        $row = $DB->get_record('local_revisioningest_result', ['resultkey' => $p['resultkey']], '*', MUST_EXIST);
        [$cm, $context] = self::context_for($row->cmid);
        if (!hash_equals($row->payloadhash, hash('sha256', $row->envelope))) { self::fail('Stored payload corrupted'); }
        $e = self::decode($row->envelope);
        return ['status' => revision::check($e, $cm, $context), 'envelope' => $row->envelope];
    }
}
