<?php
// Loaded ONLY by an instrumented runtime copy of external.php, never by the source plugin.
defined('MOODLE_INTERNAL') || die();
function revisioningest_test_barrier(string $phase, array $envelope): void {
    global $CFG, $DB;
    $directory = getenv('REVISION_INGEST_TEST_DIR');
    if (!$directory) { return; }
    $root = dirname(__DIR__);
    $allowed = realpath($root . '/runtime/verification');
    $actual = realpath($directory);
    if (!$allowed || !$actual || !str_starts_with($actual . DIRECTORY_SEPARATOR, $allowed . DIRECTORY_SEPARATOR) ||
            $CFG->wwwroot !== 'http://localhost:8081' || $CFG->dboptions['dbport'] != 55433 ||
            realpath($CFG->dataroot) !== realpath($root . '/runtime/moodledata')) {
        throw new RuntimeException('Invalid isolated barrier setup');
    }
    $control = json_decode(file_get_contents($directory . '/control.json'), true, 512, JSON_THROW_ON_ERROR);
    if ($envelope['result_id'] !== $control['result_id']) { return; }
    if (!preg_match('/^[a-z_]+$/D', $control['case'])) { throw new RuntimeException('Invalid barrier case'); }
    $directory .= '/' . $control['case'];
    $marker = ['phase' => $phase, 'php_pid' => getmypid(),
        'database_pid' => (int)$DB->get_field_sql('SELECT pg_backend_pid()'), 'time' => microtime(true),
        'result_id' => $envelope['result_id']];
    $path = $directory . '/' . $phase . '-' . getmypid() . '.json';
    file_put_contents($path . '.tmp', json_encode($marker, JSON_THROW_ON_ERROR));
    rename($path . '.tmp', $path);
    $gate = match ($phase) { 'validated' => 'release-validation', 'locked' => 'release-store', default => null };
    if ($gate === null) { return; }
    $deadline = microtime(true) + 25;
    while (!file_exists($directory . '/' . $gate)) {
        if (microtime(true) > $deadline) { throw new RuntimeException('Verification barrier timed out: ' . $phase); }
        usleep(10000);
        clearstatcache();
    }
}
