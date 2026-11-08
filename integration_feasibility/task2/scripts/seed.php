<?php
// Synthetic test setup through Moodle APIs; never run against a university site.
define('CLI_SCRIPT', true);
require((getenv('TASK2_MOODLE_ROOT') ?: '/var/www/moodle') . '/config.php');
require_once($CFG->dirroot . '/user/lib.php');
require_once($CFG->dirroot . '/course/lib.php');
require_once($CFG->dirroot . '/course/modlib.php');
require_once($CFG->dirroot . '/lib/enrollib.php');
require_once($CFG->dirroot . '/lib/filelib.php');
require_once($CFG->dirroot . '/lib/accesslib.php');
require_once($CFG->dirroot . '/lib/externallib.php');
require_once($CFG->dirroot . '/mod/assign/locallib.php');
require_once($CFG->dirroot . '/webservice/lib.php');

if ($CFG->wwwroot !== 'http://localhost:8080' || $CFG->dbname !== 'moodle_task2') {
    throw new RuntimeException('This script is restricted to the isolated task2 site.');
}
$taskroot = dirname(__DIR__);
if (file_exists($taskroot . '/runtime/manifest.json') && file_exists($taskroot . '/runtime/tokens.json')) {
    $existing = json_decode(file_get_contents($taskroot . '/runtime/manifest.json'), true, 512, JSON_THROW_ON_ERROR);
    if ($existing['site'] !== $CFG->wwwroot || !$DB->record_exists('course', ['id' => $existing['course_id'], 'shortname' => 'TASK2_COURSE'])) {
        throw new RuntimeException('Existing bindings do not match this test database; use a fresh isolated runtime.');
    }
    echo "Existing synthetic setup preserved, including historical attempt bindings.\n";
    exit;
}
$admin = get_admin();
\core\session\manager::set_user($admin);
set_config('enablewebservices', 1);
set_config('webserviceprotocols', 'rest');
set_config('noemailever', 1);
set_config('forcelogin', 1);
set_config('sitepolicy', '');
set_config('sitepolicyguest', '');

function task2_user(string $suffix, string $lastname): stdClass {
    global $DB, $CFG;
    $username = 'task2' . $suffix;
    $user = $DB->get_record('user', ['username' => $username, 'mnethostid' => $CFG->mnet_localhost_id]);
    if (!$user) {
        $id = user_create_user((object)[
            'username' => $username, 'password' => getenv('TASK2_USER_PASSWORD'),
            'auth' => 'manual', 'confirmed' => 1, 'firstname' => 'Synthetic', 'lastname' => $lastname,
            'email' => $username . '@task2.invalid', 'idnumber' => 'TASK2_' . strtoupper($suffix),
            'mnethostid' => $CFG->mnet_localhost_id, 'lang' => 'en', 'timezone' => 'Australia/Sydney',
        ]);
        $user = $DB->get_record('user', ['id' => $id], '*', MUST_EXIST);
    }
    return $user;
}
$users = [
    'a' => task2_user('a', 'Student A'), 'b' => task2_user('b', 'Student B'),
    'teacher' => task2_user('teacher', 'Teacher'), 'connector' => task2_user('connector', 'Connector'),
    'outsider' => task2_user('outsider', 'Unenrolled Student'),
];
$course = $DB->get_record('course', ['shortname' => 'TASK2_COURSE']);
if (!$course) {
    $categoryid = $DB->get_field_sql('SELECT MIN(id) FROM {course_categories}');
    $course = create_course((object)[
        'fullname' => 'Synthetic connector feasibility', 'shortname' => 'TASK2_COURSE',
        'category' => $categoryid, 'format' => 'topics', 'numsections' => 1, 'visible' => 1,
        'summary' => 'Local controlled records only. No real student data.', 'summaryformat' => FORMAT_PLAIN,
    ]);
}
$context = context_course::instance($course->id);
$system = context_system::instance();
$studentrole = $DB->get_field('role', 'id', ['shortname' => 'student'], MUST_EXIST);
$teacherrole = $DB->get_field('role', 'id', ['shortname' => 'editingteacher'], MUST_EXIST);
$connectorrole = $DB->get_field('role', 'id', ['shortname' => 'task2connector']);
if (!$connectorrole) {
    $connectorrole = create_role('Task2 course connector', 'task2connector', 'Restricted local feasibility role');
}
foreach (['moodle/course:view', 'mod/assign:view', 'mod/assign:grade', 'mod/assign:viewgrades',
          'mod/assign:viewownsubmissionsummary', 'moodle/user:viewdetails'] as $capability) {
    assign_capability($capability, CAP_ALLOW, $connectorrole, $system->id, true);
}
$wsrole = $DB->get_field('role', 'id', ['shortname' => 'task2rest']);
if (!$wsrole) {
    $wsrole = create_role('Task2 REST access', 'task2rest', 'REST transport only; function permissions still apply');
}
assign_capability('webservice/rest:use', CAP_ALLOW, $wsrole, $system->id, true);
$enrol = enrol_get_plugin('manual');
$enrolinstance = null;
foreach (enrol_get_instances($course->id, false) as $instance) {
    if ($instance->enrol === 'manual') {
        $enrolinstance = $instance;
        break;
    }
}
if (!$enrolinstance) {
    $instanceid = $enrol->add_instance($course, ['status' => ENROL_INSTANCE_ENABLED]);
    $enrolinstance = $DB->get_record('enrol', ['id' => $instanceid], '*', MUST_EXIST);
}
foreach (['a' => $studentrole, 'b' => $studentrole, 'teacher' => $teacherrole, 'connector' => $connectorrole] as $key => $roleid) {
    $enrol->enrol_user($enrolinstance, $users[$key]->id, $roleid);
}
foreach ($users as $user) {
    role_assign($wsrole, $user->id, $system->id);
}

$assignments = [];
foreach (['main' => 'Main controlled assignment', 'other' => 'Association control assignment'] as $key => $name) {
    $record = $DB->get_record('assign', ['course' => $course->id, 'name' => $name]);
    if (!$record) {
        $module = (object)[
            'modulename' => 'assign', 'module' => $DB->get_field('modules', 'id', ['name' => 'assign']),
            'course' => $course->id, 'name' => $name, 'section' => 0, 'visible' => 1,
            'intro' => 'Synthetic Processing submission for the connector experiment.', 'introformat' => FORMAT_PLAIN,
            'showdescription' => 1, 'groupmode' => 0, 'groupingid' => 0, 'completion' => 0,
            'completiongradeitemnumber' => '', 'completionview' => 0, 'completionexpected' => 0,
            'submissiondrafts' => 0, 'requiresubmissionstatement' => 0,
            'sendnotifications' => 0, 'sendlatenotifications' => 0, 'sendstudentnotifications' => 0,
            'duedate' => 0, 'cutoffdate' => 0, 'gradingduedate' => 0, 'allowsubmissionsfromdate' => 0,
            'grade' => 0, 'teamsubmission' => 0, 'requireallteammemberssubmit' => 0,
            'blindmarking' => 0, 'markingworkflow' => 0, 'markingallocation' => 0,
            'attemptreopenmethod' => 'manual', 'maxattempts' => 3,
            'assignsubmission_file_enabled' => 1, 'assignsubmission_file_maxfiles' => 5,
            'assignsubmission_file_maxsizebytes' => 1048576, 'assignsubmission_file_filetypes' => '.pde',
            'assignfeedback_comments_enabled' => 1, 'assignfeedback_comments_commentinline' => 0,
            'assignsubmission_onlinetext_enabled' => 0, 'assignfeedback_file_enabled' => 0,
            'assignfeedback_editpdf_enabled' => 0, 'assignfeedback_offline_enabled' => 0,
        ];
        $created = add_moduleinfo($module, $course);
        $record = $DB->get_record('assign', ['id' => $created->instance], '*', MUST_EXIST);
    }
    $cm = get_coursemodule_from_instance('assign', $record->id, $course->id, false, MUST_EXIST);
    $assignments[$key] = ['instance' => $record, 'cm' => $cm];
}

function task2_submit(array $assignment, stdClass $user, string $fixture): stdClass {
    global $taskroot, $course;
    \core\session\manager::set_user($user);
    $cm = $assignment['cm'];
    $assign = new assign(context_module::instance($cm->id), $cm, $course);
    $draftid = file_get_unused_draft_itemid();
    get_file_storage()->create_file_from_pathname((object)[
        'contextid' => context_user::instance($user->id)->id, 'component' => 'user',
        'filearea' => 'draft', 'itemid' => $draftid, 'filepath' => '/', 'filename' => 'Task2Sketch.pde',
    ], $taskroot . '/fixtures/' . $fixture . '/Task2Sketch.pde');
    $notices = [];
    if (!$assign->save_submission((object)['files_filemanager' => $draftid], $notices)) {
        throw new RuntimeException('Could not save synthetic submission: ' . json_encode($notices));
    }
    return $assign->get_user_submission($user->id, false);
}

$bindings = [];
foreach ([['a1_main', 'a', 'main', 'a1'], ['b1_main', 'b', 'main', 'b1'],
          ['a1_other', 'a', 'other', 'a1'], ['invalid_other', 'b', 'other', 'invalid']] as [$key, $student, $assessment, $fixture]) {
    $assignment = $assignments[$assessment];
    $sub = $DB->get_record('assign_submission', ['assignment' => $assignment['instance']->id, 'userid' => $users[$student]->id, 'latest' => 1]);
    if (!$sub) {
        $sub = task2_submit($assignment, $users[$student], $fixture);
    }
    $bindings[$key] = [
        'fixture' => $fixture, 'content_hash' => hash_file('sha256', $taskroot . '/fixtures/' . $fixture . '/Task2Sketch.pde'),
        'identity' => [
            'course_id' => (int)$course->id, 'course_module_id' => (int)$assignment['cm']->id,
            'assignment_id' => (int)$assignment['instance']->id, 'user_id' => (int)$users[$student]->id,
            'submission_id' => (int)$sub->id, 'attempt_number' => (int)$sub->attemptnumber,
            'modified_at' => (int)$sub->timemodified,
        ],
    ];
}
\core\session\manager::set_user($admin);
$manager = new webservice();
$service = $DB->get_record('external_services', ['shortname' => 'task2_connector']);
if (!$service) {
    $serviceid = $manager->add_external_service((object)[
        'name' => 'Task2 local connector', 'shortname' => 'task2_connector', 'enabled' => 1,
        'restrictedusers' => 1, 'requiredcapability' => '', 'downloadfiles' => 1, 'uploadfiles' => 0,
    ]);
    foreach (['mod_assign_get_assignments', 'mod_assign_get_submission_status', 'mod_assign_get_grades',
              'mod_assign_get_submissions', 'mod_assign_save_grade'] as $function) {
        $manager->add_external_function_to_service($function, $serviceid);
    }
    $service = $DB->get_record('external_services', ['id' => $serviceid], '*', MUST_EXIST);
}
$tokens = [];
foreach ($users as $key => $user) {
    if (!$DB->record_exists('external_services_users', ['externalserviceid' => $service->id, 'userid' => $user->id])) {
        $manager->add_ws_authorised_user((object)['externalserviceid' => $service->id, 'userid' => $user->id, 'validuntil' => 0, 'iprestriction' => '']);
    }
    $existing = $DB->get_record('external_tokens', ['externalserviceid' => $service->id, 'userid' => $user->id]);
    $tokens[$key] = $existing ? $existing->token : external_generate_token(EXTERNAL_TOKEN_PERMANENT, $service, $user->id, $system);
}
$manifest = [
    'site' => $CFG->wwwroot, 'course_id' => (int)$course->id, 'bindings' => $bindings,
    'users' => array_map(fn($user) => ['id' => (int)$user->id, 'username' => $user->username], $users),
    'service_id' => (int)$service->id, 'created_at_utc' => gmdate('c'),
];
file_put_contents($taskroot . '/runtime/tokens.json', json_encode($tokens, JSON_PRETTY_PRINT));
file_put_contents($taskroot . '/runtime/manifest.json', json_encode($manifest, JSON_PRETTY_PRINT));
file_put_contents($taskroot . '/evidence/seed-manifest.json', json_encode($manifest, JSON_PRETTY_PRINT));
echo json_encode(['course_id' => $course->id, 'bindings' => count($bindings), 'tokens' => 'Written privately; values omitted'], JSON_PRETTY_PRINT) . "\n";
