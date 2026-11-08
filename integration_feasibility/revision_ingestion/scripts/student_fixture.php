<?php
// CLI-only mutation helper for the separate synthetic student course.
if (PHP_SAPI !== 'cli') { throw new RuntimeException('CLI required'); }
define('CLI_SCRIPT', true);
$root = dirname(__DIR__);
if (realpath(getenv('REVISION_MOODLE_ROOT')) !== realpath($root . '/runtime/moodle')) { throw new RuntimeException('Wrong runtime'); }
require(getenv('REVISION_MOODLE_ROOT') . '/config.php');
if ($CFG->wwwroot !== 'http://localhost:8081' || $CFG->dbhost !== '127.0.0.1' ||
        $CFG->dboptions['dbport'] != 55433 || $CFG->dbname !== 'moodle_task2' ||
        realpath($CFG->dataroot) !== realpath($root . '/runtime/moodledata')) { throw new RuntimeException('Wrong site'); }
\core\session\manager::set_user(get_admin());
$manifest = json_decode(file_get_contents($root . '/runtime/student-manifest.json'), true, 512, JSON_THROW_ON_ERROR);
if (!$DB->record_exists('course', ['id' => $manifest['course_id'], 'shortname' => 'REVISION_STUDENT_VIEW'])) {
    throw new RuntimeException('Missing synthetic course');
}
$i = $manifest['bindings']['a1_main']['identity'];
$input = json_decode(stream_get_contents(STDIN), true, 512, JSON_THROW_ON_ERROR);
$action = $input['action'];
if (!preg_match('/^[a-f0-9]{64}$/D', $input['key'] ?? '')) { throw new RuntimeException('Invalid result key'); }
$row = $DB->get_record('local_revisioningest_result', ['resultkey' => $input['key'] ?? ''], '*', IGNORE_MISSING);
if ($row && (int)$row->cmid !== $i['course_module_id']) { throw new RuntimeException('Wrong result'); }
$fs = get_file_storage();
$files = $fs->get_area_files(context_module::instance($i['course_module_id'])->id, 'assignsubmission_file',
    'submission_files', $i['submission_id'], 'id ASC', false);
$file = reset($files);
if (!$file) { throw new RuntimeException('Missing synthetic source file'); }
function view_replace($file, $content) {
    $fs = get_file_storage();
    $temp = $fs->create_file_from_string((object)['contextid' => $file->get_contextid(),
        'component' => 'local_revisioningest', 'filearea' => 'verification', 'itemid' => 0, 'filepath' => '/',
        'filename' => bin2hex(random_bytes(12)) . '.pde', 'userid' => $file->get_userid()], $content);
    try { $file->replace_file_with($temp); } finally { $temp->delete(); }
}
switch ($action) {
    case 'probe':
        $cm = get_coursemodule_from_id('assign', $i['course_module_id'], $manifest['course_id'], false, MUST_EXIST);
        try {
            $decoded = \local_revisioningest\external::decode($input['envelope']);
            $output = ['revision' => \local_revisioningest\revision::check($decoded, $cm, context_module::instance($cm->id))];
        } catch (\invalid_parameter_exception $error) {
            $output = ['decoder_error' => $error->debuginfo];
        }
        break;
    case 'count':
        $output = ['count' => (int)(bool)$row];
        break;
    case 'cleanupkey':
        $runid = $input['run_id'] ?? '';
        $label = $input['label'] ?? '';
        if (!preg_match('/^[a-f0-9]{32}$/D', $runid) || !preg_match('/^(boundary|state)_[a-z_]+$/D', $label) ||
                !hash_equals($input['key'], hash('sha256', $runid . ':' . $label))) {
            throw new RuntimeException('Refusing to delete a non-test result');
        }
        if ($row) { $DB->delete_records('local_revisioningest_result', ['id' => $row->id, 'cmid' => $i['course_module_id']]); }
        $output = ['count' => $DB->count_records('local_revisioningest_result', ['resultkey' => $input['key']])];
        break;
    case 'snapshot':
        if (!$row) { throw new RuntimeException('Missing result'); }
        $output = ['row' => (array)$row, 'file' => (array)$DB->get_record('files', ['id' => $file->get_id()], '*', MUST_EXIST),
            'bytes' => base64_encode($file->get_content()),
            'modified' => (int)$DB->get_field('assign_submission', 'timemodified', ['id' => $i['submission_id']], MUST_EXIST),
            'workflow' => (int)$DB->get_field('assign', 'markingworkflow', ['id' => $i['assignment_id']], MUST_EXIST)];
        break;
    case 'setrow':
        if (!$row) { throw new RuntimeException('Missing result'); }
        $row->envelope = $input['envelope'];
        $row->payloadhash = $input['hash'];
        $DB->update_record('local_revisioningest_result', $row);
        $output = ['ok' => true];
        break;
    case 'insertrow':
        if (!$row) { throw new RuntimeException('Missing source result'); }
        $row->resultkey = $input['newkey'];
        $row->envelope = $input['envelope'];
        $row->payloadhash = hash('sha256', $row->envelope);
        unset($row->id);
        $output = ['id' => $DB->insert_record('local_revisioningest_result', $row)];
        break;
    case 'deleterow':
        $inserted = $DB->get_record('local_revisioningest_result', ['id' => $input['id']], '*', MUST_EXIST);
        if ((int)$inserted->cmid !== $i['course_module_id'] || $inserted->resultkey !== $input['newkey']) {
            throw new RuntimeException('Wrong temporary row');
        }
        $DB->delete_records('local_revisioningest_result', ['id' => $inserted->id]);
        $output = ['ok' => true];
        break;
    case 'mutatefile':
        view_replace($file, $file->get_content() . "\n// Student-view stale test\n");
        $output = ['ok' => true];
        break;
    case 'restore':
        $s = $input['snapshot'];
        if ((int)$s['row']['id'] !== (int)$row->id || (int)$s['file']['id'] !== (int)$file->get_id()) {
            throw new RuntimeException('Wrong restoration target');
        }
        $DB->update_record('local_revisioningest_result', (object)$s['row']);
        view_replace($file, base64_decode($s['bytes'], true));
        $DB->update_record('files', (object)$s['file']);
        $DB->set_field('assign_submission', 'timemodified', $s['modified'], ['id' => $i['submission_id']]);
        $DB->set_field('assign', 'markingworkflow', $s['workflow'], ['id' => $i['assignment_id']]);
        $output = ['ok' => true];
        break;
    case 'timestamp':
        $DB->set_field('assign_submission', 'timemodified', $input['value'], ['id' => $i['submission_id']]);
        $output = ['ok' => true];
        break;
    case 'workflow':
        $DB->set_field('assign', 'markingworkflow', $input['value'], ['id' => $i['assignment_id']]);
        $output = ['ok' => true];
        break;
    default: throw new RuntimeException('Unknown action');
}
echo json_encode($output, JSON_THROW_ON_ERROR) . "\n";
