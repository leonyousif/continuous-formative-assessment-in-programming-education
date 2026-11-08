<?php
namespace local_revisioningest;

defined('MOODLE_INTERNAL') || die();

/** Select only records bound to the logged-in student's assignment and attempt. */
class student_view {
    public static function attempts($assignmentid, $userid) {
        global $DB;
        return array_values($DB->get_records('assign_submission', [
            'assignment' => $assignmentid, 'userid' => $userid, 'groupid' => 0,
        ], 'attemptnumber DESC', '*'));
    }

    /** A malformed row whose identity cannot be determined fails closed for the assignment. */
    public static function result($cm, $context, $submission, $userid) {
        global $DB;
        $candidates = [];
        $stale = false;
        $bad = false;
        foreach ($DB->get_records('local_revisioningest_result', ['cmid' => $cm->id], 'id ASC') as $row) {
            $raw = json_decode($row->envelope, true);
            $identity = is_array($raw) ? ($raw['identity'] ?? null) : null;
            if (!is_array($identity) || !isset($identity['user_id'], $identity['submission_id'], $identity['attempt_number'])) {
                $bad = true;
                continue;
            }
            if ((int)$identity['user_id'] !== (int)$userid ||
                    (int)$identity['submission_id'] !== (int)$submission->id ||
                    (int)$identity['attempt_number'] !== (int)$submission->attemptnumber) {
                continue;
            }
            try {
                if (!hash_equals($row->payloadhash, hash('sha256', $row->envelope))) {
                    $bad = true;
                    continue;
                }
                $e = external::decode($row->envelope);
                if ((int)$e['identity']['course_module_id'] !== (int)$cm->id ||
                        (int)$e['identity']['course_id'] !== (int)$cm->course ||
                        (int)$e['identity']['assignment_id'] !== (int)$cm->instance) {
                    $bad = true;
                    continue;
                }
                $revision = revision::check($e, $cm, $context);
                if ($revision !== 'current') {
                    if ($revision === 'stale') { $stale = true; } else { $bad = true; }
                    continue;
                }
                $display = self::project($e['result']);
                if ($display === null) { $bad = true; continue; }
                // Result IDs identify deliveries, not different analysis content.
                unset($e['result_id']);
                $key = hash('sha256', self::canonical($e));
                $candidates[$key] = ['state' => $e['state'], 'display' => $display];
            } catch (\Throwable $ex) {
                // Never display partial results when validation or file access fails.
                $bad = true;
            }
        }
        if ($bad || count($candidates) > 1) { return ['status' => 'unresolved']; }
        if ($candidates) { return ['status' => 'current', 'data' => reset($candidates)]; }
        return ['status' => $stale ? 'stale' : 'missing'];
    }

    private static function canonical($value) {
        if (is_array($value)) {
            if (!array_is_list($value)) { ksort($value, SORT_STRING); }
            foreach ($value as $key => $part) { $value[$key] = self::canonical_value($part); }
        }
        return json_encode($value, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_THROW_ON_ERROR);
    }
    private static function canonical_value($value) {
        if (!is_array($value)) { return $value; }
        if (!array_is_list($value)) { ksort($value, SORT_STRING); }
        foreach ($value as $key => $part) { $value[$key] = self::canonical_value($part); }
        return $value;
    }

    /** Return only explicitly allowed display fields, never the source envelope. */
    private static function project($result) {
        $source = $result['student_display'] ?? null;
        if (!is_array($source) || !is_array($source['topic_results'] ?? null) ||
                !is_array($source['pdps_results'] ?? null) || !is_array($source['out_of_scope_results'] ?? null)) {
            return null;
        }
        $groups = $source['topic_results'];
        $groups['Design considerations'] = $source['pdps_results'];
        $groups['Out of scope'] = $source['out_of_scope_results'];
        $output = [];
        foreach ($groups as $name => $rules) {
            if (!is_string($name) || !is_array($rules)) { return null; }
            $items = [];
            foreach ($rules as $rule) {
                if (!is_array($rule) || !is_string($rule['rule_name'] ?? null) ||
                        !is_string($rule['description'] ?? null) || !is_string($rule['feedback'] ?? null) ||
                        !in_array($rule['result'] ?? null, ['pass', 'fail', 'N/A'], true) ||
                        ($result['rules'][$rule['rule_name']] ?? null) !== $rule['result']) { return null; }
                $lines = $result['matches'][$rule['rule_name']] ?? [];
                if (!$lines) {
                    $lines = [];
                    foreach (($result['violations'][$rule['rule_name']] ?? []) as $violation) {
                        if (is_array($violation) && isset($violation['line'])) { $lines[] = $violation['line']; }
                    }
                }
                if (!is_array($lines)) { return null; }
                $lines = array_values(array_filter($lines, fn($line) => is_int($line) && $line > 0));
                $items[] = ['name' => $rule['rule_name'], 'description' => $rule['description'],
                    'outcome' => $rule['result'], 'guidance' => $rule['result'] === 'N/A' ? '' : $rule['feedback'],
                    'lines' => $lines];
            }
            if ($items) { $output[$name] = $items; }
        }
        $metrics = [];
        foreach ($result['metrics'] as $name => $value) {
            if (!is_string($name) || (!is_int($value) && !is_float($value)) || !is_finite((float)$value)) { return null; }
            $metrics[$name] = $value;
        }
        return ['groups' => $output, 'metrics' => $metrics];
    }
}
