<?php
// CLI only. Never copy this file into Moodle's public directory.
if (PHP_SAPI !== 'cli') { throw new RuntimeException('CLI required'); }
define('CLI_SCRIPT', true);
$root = dirname(__DIR__);
$expected = realpath($root . '/runtime/moodle');
if (!$expected || realpath(getenv('REVISION_MOODLE_ROOT')) !== $expected) {
    throw new RuntimeException('Only the revision_ingestion runtime is allowed');
}
require($expected . '/config.php');
if ($CFG->wwwroot !== 'http://localhost:8081' || $CFG->dbhost !== '127.0.0.1' ||
        $CFG->dboptions['dbport'] != 55433 || $CFG->dbname !== 'moodle_task2' ||
        realpath($CFG->dataroot) !== realpath($root . '/runtime/moodledata') ||
        !$DB->record_exists('course', ['id' => 2, 'shortname' => 'TASK2_COURSE'])) {
    throw new RuntimeException('Refusing a non-isolated synthetic site');
}
\core\session\manager::set_user(get_admin());
$input = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);

function fixture_snapshot(): array {
    global $DB;
    $submission = $DB->get_record('assign_submission', ['id' => 1, 'assignment' => 1, 'userid' => 3], '*', MUST_EXIST);
    $context = context_module::instance(2);
    $files = get_file_storage()->get_area_files($context->id, 'assignsubmission_file', 'submission_files', 1, 'id ASC', false);
    $state = ['submission' => (array)$submission, 'files' => []];
    foreach ($files as $file) {
        $state['files'][] = ['record' => (array)$DB->get_record('files', ['id' => $file->get_id()], '*', MUST_EXIST),
            'sha256' => hash('sha256', $file->get_content()), 'content_base64' => base64_encode($file->get_content())];
    }
    if (!$state['files']) { throw new RuntimeException('Missing fixture files'); }
    return $state;
}

function fixture_replace(array $saved, string $content): void {
    $fs = get_file_storage();
    $file = $fs->get_file_by_id($saved['record']['id']);
    if (!$file || $file->get_component() !== 'assignsubmission_file' || $file->get_itemid() != 1) {
        throw new RuntimeException('Unexpected fixture file');
    }
    $record = ['contextid' => $file->get_contextid(), 'component' => 'local_revisioningest',
        'filearea' => 'verification', 'itemid' => 0, 'filepath' => '/',
        'filename' => bin2hex(random_bytes(12)) . '.pde', 'userid' => $file->get_userid()];
    $temp = $fs->create_file_from_string($record, $content);
    try { $file->replace_file_with($temp); }
    finally { $temp->delete(); }
}

switch ($input['action']) {
    case 'snapshot':
        $output = fixture_snapshot();
        break;
    case 'mutate':
        $before = fixture_snapshot();
        if ($before !== $input['snapshot']) { throw new RuntimeException('Fixture differs from backup'); }
        $saved = $before['files'][0];
        fixture_replace($saved, base64_decode($saved['content_base64'], true) . "\n// isolated verification mutation\n");
        if (!empty($input['change_timestamp'])) {
            $DB->set_field('assign_submission', 'timemodified', $before['submission']['timemodified'] + 1, ['id' => 1]);
        }
        $output = fixture_snapshot();
        break;
    case 'restore':
        $saved = $input['snapshot'];
        if ($saved['submission']['id'] != 1 || $saved['submission']['assignment'] != 1 || $saved['submission']['userid'] != 3) {
            throw new RuntimeException('Unexpected restoration target');
        }
        foreach ($saved['files'] as $file) {
            if ($file['record']['itemid'] != 1 || $file['record']['component'] !== 'assignsubmission_file' ||
                    !hash_equals($file['sha256'], hash('sha256', base64_decode($file['content_base64'], true)))) {
                throw new RuntimeException('Invalid backup');
            }
            fixture_replace($file, base64_decode($file['content_base64'], true));
            // Restore all file metadata as well as the original bytes and stable file id.
            $DB->update_record('files', (object)$file['record']);
        }
        $DB->set_field('assign_submission', 'timemodified', $saved['submission']['timemodified'], ['id' => 1]);
        $output = fixture_snapshot();
        if ($output !== $saved) { throw new RuntimeException('Fixture restoration differs from backup'); }
        break;
    case 'row':
        $key = $input['resultkey'];
        if (!preg_match('/^[a-f0-9]{64}$/D', $key)) { throw new RuntimeException('Invalid key'); }
        $rows = array_values($DB->get_records('local_revisioningest_result', ['resultkey' => $key]));
        $output = ['count' => count($rows), 'rows' => $rows];
        break;
    case 'environment':
        $output = ['php' => PHP_VERSION, 'moodle' => $CFG->release, 'dbport' => $CFG->dboptions['dbport'],
            'lock_factory' => \core\lock\lock_config::get_lock_factory_class(),
            'database' => $DB->get_field_sql('SELECT version()')];
        break;
    case 'activity':
        [$insql, $params] = $DB->get_in_or_equal(array_map('intval', $input['pids']), SQL_PARAMS_NAMED);
        $output = array_values($DB->get_records_sql("SELECT pid, state, query FROM pg_stat_activity WHERE pid $insql", $params));
        break;
    default:
        throw new RuntimeException('Unknown verification action');
}
echo json_encode($output, JSON_THROW_ON_ERROR | JSON_UNESCAPED_SLASHES) . "\n";
