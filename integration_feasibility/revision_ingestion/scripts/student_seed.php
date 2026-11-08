<?php
// Create a separate synthetic course in the copied runtime, never the original site.
define('CLI_SCRIPT', true);
$root = dirname(__DIR__);
if (realpath(getenv('REVISION_MOODLE_ROOT')) !== realpath($root . '/runtime/moodle')) { throw new RuntimeException('Wrong runtime'); }
require(getenv('REVISION_MOODLE_ROOT') . '/config.php');
require_once($CFG->dirroot . '/course/lib.php');
require_once($CFG->dirroot . '/course/modlib.php');
require_once($CFG->dirroot . '/lib/enrollib.php');
require_once($CFG->dirroot . '/lib/filelib.php');
require_once($CFG->dirroot . '/mod/assign/locallib.php');
if ($CFG->wwwroot !== 'http://localhost:8081' || $CFG->dboptions['dbport'] != 55433 ||
        realpath($CFG->dataroot) !== realpath($root . '/runtime/moodledata')) { throw new RuntimeException('Wrong site'); }
\core\session\manager::set_user(get_admin());
$manifestpath = $root . '/runtime/student-manifest.json';
if (file_exists($manifestpath)) { echo "Existing student fixtures preserved.\n"; exit; }
$shortname = 'REVISION_STUDENT_VIEW';
if ($DB->record_exists('course', ['shortname' => $shortname])) { throw new RuntimeException('Course exists without manifest'); }
$course = create_course((object)[
    'fullname' => 'Synthetic student feedback test', 'shortname' => $shortname,
    'category' => $DB->get_field_sql('SELECT MIN(id) FROM {course_categories}'),
    'format' => 'topics', 'numsections' => 1, 'visible' => 1, 'summary' => '', 'summaryformat' => FORMAT_PLAIN,
]);
$enrol = enrol_get_plugin('manual');
$instances = array_filter(enrol_get_instances($course->id, false), fn($item) => $item->enrol === 'manual');
$enrolinstance = $instances ? reset($instances) : $DB->get_record('enrol', ['id' => $enrol->add_instance($course)], '*', MUST_EXIST);
$studentrole = $DB->get_field('role', 'id', ['shortname' => 'student'], MUST_EXIST);
$connectorrole = $DB->get_field('role', 'id', ['shortname' => 'task2connector'], MUST_EXIST);
$users = [];
foreach (['a' => 'task2a', 'b' => 'task2b', 'connector' => 'task2connector'] as $key => $username) {
    $users[$key] = $DB->get_record('user', ['username' => $username], '*', MUST_EXIST);
    $enrol->enrol_user($enrolinstance, $users[$key]->id, $key === 'connector' ? $connectorrole : $studentrole);
}
$assignments = [];
foreach (['main' => 'Student feedback: main', 'other' => 'Student feedback: second'] as $key => $name) {
    $module = (object)[
        'modulename' => 'assign', 'module' => $DB->get_field('modules', 'id', ['name' => 'assign']),
        'course' => $course->id, 'name' => $name, 'section' => 0, 'visible' => 1,
        'intro' => 'Synthetic data for student view verification.', 'introformat' => FORMAT_PLAIN,
        'showdescription' => 1, 'groupmode' => 0, 'groupingid' => 0, 'completion' => 0,
        'completiongradeitemnumber' => '', 'completionview' => 0, 'completionexpected' => 0,
        'submissiondrafts' => 0, 'requiresubmissionstatement' => 0, 'sendnotifications' => 0,
        'sendlatenotifications' => 0, 'sendstudentnotifications' => 0, 'duedate' => 0, 'cutoffdate' => 0,
        'gradingduedate' => 0, 'allowsubmissionsfromdate' => 0, 'grade' => 0, 'teamsubmission' => 0,
        'requireallteammemberssubmit' => 0, 'blindmarking' => 0, 'markingworkflow' => 0, 'markingallocation' => 0,
        'attemptreopenmethod' => 'manual', 'maxattempts' => 3,
        'assignsubmission_file_enabled' => 1, 'assignsubmission_file_maxfiles' => 5,
        'assignsubmission_file_maxsizebytes' => 1048576, 'assignsubmission_file_filetypes' => '.pde',
        'assignfeedback_comments_enabled' => 1, 'assignfeedback_comments_commentinline' => 0,
        'assignsubmission_onlinetext_enabled' => 0, 'assignfeedback_file_enabled' => 0, 'assignfeedback_editpdf_enabled' => 0,
    ];
    $created = add_moduleinfo($module, $course);
    $cm = get_coursemodule_from_instance('assign', $created->instance, $course->id, false, MUST_EXIST);
    $assignments[$key] = new assign(context_module::instance($cm->id), $cm, $course);
}
function view_submit($assignment, $user, $fixture, $course, $root) {
    \core\session\manager::set_user($user);
    $draft = file_get_unused_draft_itemid();
    $source = dirname($root) . '/task2/fixtures/' . $fixture . '/Task2Sketch.pde';
    get_file_storage()->create_file_from_pathname((object)[
        'contextid' => context_user::instance($user->id)->id, 'component' => 'user', 'filearea' => 'draft',
        'itemid' => $draft, 'filepath' => '/', 'filename' => 'Task2Sketch.pde',
    ], $source);
    $notices = [];
    if (!$assignment->save_submission((object)['files_filemanager' => $draft], $notices)) {
        throw new RuntimeException('Could not save synthetic submission: ' . json_encode($notices));
    }
    $sub = $assignment->get_user_submission($user->id, false);
    return ['fixture' => $fixture, 'content_hash' => hash_file('sha256', $source), 'identity' => [
        'course_id' => (int)$course->id, 'course_module_id' => (int)$assignment->get_course_module()->id,
        'assignment_id' => (int)$assignment->get_instance()->id, 'user_id' => (int)$user->id,
        'submission_id' => (int)$sub->id, 'attempt_number' => (int)$sub->attemptnumber,
        'modified_at' => (int)$sub->timemodified,
    ]];
}
$bindings = [];
foreach ([['a1_main', 'a', 'main', 'a1'], ['b1_main', 'b', 'main', 'b1'],
        ['a1_other', 'a', 'other', 'a1'], ['invalid_other', 'b', 'other', 'invalid']] as [$name, $user, $assignment, $fixture]) {
    $bindings[$name] = view_submit($assignments[$assignment], $users[$user], $fixture, $course, $root);
}
\core\session\manager::set_user(get_admin());
$assignments['main']->save_grade($users['a']->id, (object)[
    'grade' => -1, 'attemptnumber' => 0, 'addattempt' => true, 'workflowstate' => '',
    'applytoall' => false, 'sendstudentnotifications' => false,
    'assignfeedbackcomments_editor' => ['text' => '', 'format' => FORMAT_HTML],
]);
$bindings['a2_main'] = view_submit($assignments['main'], $users['a'], 'a2', $course, $root);
if ($bindings['a2_main']['identity']['attempt_number'] !== 1) { throw new RuntimeException('Second attempt not created'); }
file_put_contents($manifestpath, json_encode(['course_id' => $course->id, 'bindings' => $bindings], JSON_PRETTY_PRINT));
echo "Separate synthetic student-view fixtures created.\n";
