<?php
// Controlled mutations and read-only snapshots for this synthetic site only.
define('CLI_SCRIPT', true);
require((getenv('TASK2_MOODLE_ROOT') ?: '/var/www/moodle') . '/config.php');
require_once($CFG->dirroot . '/mod/assign/locallib.php');
require_once($CFG->dirroot . '/lib/filelib.php');
if ($CFG->wwwroot !== 'http://localhost:8080' || $CFG->dbname !== 'moodle_task2') {
    throw new RuntimeException('Not the isolated task2 site.');
}
$taskroot = dirname(__DIR__);
$manifest = json_decode(file_get_contents($taskroot . '/runtime/manifest.json'), true, 512, JSON_THROW_ON_ERROR);
$course = $DB->get_record('course', ['id' => $manifest['course_id'], 'shortname' => 'TASK2_COURSE'], '*', MUST_EXIST);
$action = $argv[1] ?? 'snapshot';
// The live Python runner supplies its generated ID. Direct CLI use stays private.
$runid = getenv('TASK2_RUN_ID');
$output = $taskroot . '/runtime';
if ($runid !== false) {
    if (!preg_match('/^comments-[0-9a-f]{32}$/D', $runid)) {
        throw new RuntimeException('Invalid run identifier.');
    }
    $output = dirname($taskroot, 2) . '/runs/' . $runid;
    if (!is_dir($output)) {
        throw new RuntimeException('Missing comments run directory.');
    }
}
\core\session\manager::set_user(get_admin());

function task2_assign(array $binding): assign {
    global $course;
    $cm = get_coursemodule_from_instance('assign', $binding['identity']['assignment_id'], $course->id, false, MUST_EXIST);
    return new assign(context_module::instance($cm->id), $cm, $course);
}
function task2_replace(assign $assignment, int $userid, string $fixture): stdClass {
    global $taskroot, $DB;
    $user = $DB->get_record('user', ['id' => $userid], '*', MUST_EXIST);
    \core\session\manager::set_user($user);
    $draftid = file_get_unused_draft_itemid();
    get_file_storage()->create_file_from_pathname((object)[
        'contextid' => context_user::instance($userid)->id, 'component' => 'user',
        'filearea' => 'draft', 'itemid' => $draftid, 'filepath' => '/', 'filename' => 'Task2Sketch.pde',
    ], $taskroot . '/fixtures/' . $fixture . '/Task2Sketch.pde');
    $notices = [];
    if (!$assignment->save_submission((object)['files_filemanager' => $draftid], $notices)) {
        throw new RuntimeException('Synthetic revision save failed: ' . json_encode($notices));
    }
    return $assignment->get_user_submission($userid, false);
}

if ($action === 'advance_a') {
    if (isset($manifest['bindings']['a2_main'])) {
        echo json_encode(['already_advanced' => true]);
        exit;
    }
    $binding = $manifest['bindings']['a1_main'];
    $assignment = task2_assign($binding);
    $userid = $binding['identity']['user_id'];
    $grade = $assignment->get_user_grade($userid, false, $binding['identity']['attempt_number']);
    $existing = $grade ? $DB->get_field('assignfeedback_comments', 'commenttext', ['grade' => $grade->id]) : '';
    $assignment->save_grade($userid, (object)[
        'grade' => -1, 'attemptnumber' => $binding['identity']['attempt_number'],
        'addattempt' => true, 'workflowstate' => '', 'applytoall' => false, 'sendstudentnotifications' => false,
        'assignfeedbackcomments_editor' => ['text' => $existing ?: '', 'format' => FORMAT_HTML],
    ]);
    $sub = task2_replace($assignment, $userid, 'a2');
    if ((int)$sub->attemptnumber !== $binding['identity']['attempt_number'] + 1) {
        throw new RuntimeException('Reopening did not create the expected next attempt.');
    }
    $binding['fixture'] = 'a2';
    $binding['content_hash'] = hash_file('sha256', $taskroot . '/fixtures/a2/Task2Sketch.pde');
    $binding['identity']['submission_id'] = (int)$sub->id;
    $binding['identity']['attempt_number'] = (int)$sub->attemptnumber;
    $binding['identity']['modified_at'] = (int)$sub->timemodified;
    $manifest['bindings']['a2_main'] = $binding;
    file_put_contents($taskroot . '/runtime/manifest.json', json_encode($manifest, JSON_PRETTY_PRINT));
    file_put_contents($output . '/evolved-manifest.json', json_encode($manifest, JSON_PRETTY_PRINT));
    echo json_encode(['new_attempt' => $binding['identity']]);
} else if ($action === 'revise_b' || $action === 'restore_b') {
    $binding = $manifest['bindings']['b1_main'];
    $sub = task2_replace(task2_assign($binding), $binding['identity']['user_id'], $action === 'revise_b' ? 'a2' : 'b1');
    if ($action === 'restore_b') {
        $manifest['bindings']['b1_main']['identity']['modified_at'] = (int)$sub->timemodified;
        file_put_contents($taskroot . '/runtime/manifest.json', json_encode($manifest, JSON_PRETTY_PRINT));
    }
    file_put_contents($taskroot . '/runtime/revision-observed.json', json_encode([
        'submission_id' => (int)$sub->id, 'attempt_number' => (int)$sub->attemptnumber, 'modified_at' => (int)$sub->timemodified,
    ], JSON_PRETTY_PRINT));
    echo json_encode(['action' => $action, 'attempt' => (int)$sub->attemptnumber, 'modified_at' => (int)$sub->timemodified]);
} else if ($action === 'snapshot') {
    $phase = $argv[2] ?? 'current';
    if (!preg_match('/^[a-z0-9_-]+$/', $phase)) {
        throw new RuntimeException('Invalid snapshot phase.');
    }
    $ids = array_unique(array_column(array_column($manifest['bindings'], 'identity'), 'assignment_id'));
    [$insql, $params] = $DB->get_in_or_equal($ids, SQL_PARAMS_NAMED);
    $grades = array_values($DB->get_records_select('assign_grades', 'assignment ' . $insql, $params, 'assignment, userid, attemptnumber'));
    $comments = array_values($DB->get_records_sql('SELECT c.* FROM {assignfeedback_comments} c JOIN {assign_grades} g ON g.id=c.grade WHERE g.assignment ' . $insql . ' ORDER BY c.id', $params));
    $items = array_values($DB->get_records('grade_items', ['courseid' => $course->id, 'itemmodule' => 'assign']));
    $gradebook = array_values($DB->get_records_sql('SELECT gg.* FROM {grade_grades} gg JOIN {grade_items} gi ON gi.id=gg.itemid WHERE gi.courseid=:courseid AND gi.itemmodule=:module', ['courseid' => $course->id, 'module' => 'assign']));
    $snapshot = ['captured_at_utc' => gmdate('c'), 'assignment_grades' => $grades, 'feedback_comments' => $comments, 'grade_items' => $items, 'gradebook' => $gradebook];
    $numeric = array_filter($grades, fn($grade) => $grade->grade !== null && (float)$grade->grade >= 0);
    file_put_contents($output . '/moodle-snapshot-' . $phase . '.json', json_encode($snapshot, JSON_PRETTY_PRINT));
    echo json_encode(['phase' => $phase, 'grade_records' => count($grades), 'numeric_grade_records' => count($numeric), 'feedback_records' => count($comments)]);
} else {
    throw new RuntimeException('Unknown controlled state action.');
}
echo "\n";
