<?php
// CLI only, inside a fresh Compose installation. Never run on a shared site.
define('CLI_SCRIPT', true);
require('/var/www/moodle/config.php');
require_once($CFG->dirroot . '/course/lib.php');
require_once($CFG->dirroot . '/course/modlib.php');
require_once($CFG->dirroot . '/lib/enrollib.php');
require_once($CFG->dirroot . '/lib/filelib.php');
require_once($CFG->dirroot . '/mod/assign/locallib.php');
require_once($CFG->dirroot . '/user/lib.php');
require_once($CFG->dirroot . '/webservice/lib.php');
require_once($CFG->dirroot . '/lib/externallib.php');
require_once(__DIR__ . '/student_course.php');

if (PHP_SAPI !== 'cli' || $CFG->dbhost !== 'db' || $CFG->dataroot !== '/var/moodledata' ||
        $CFG->wwwroot !== 'http://localhost:' . getenv('MOODLE_PORT') || !is_file('/demo/state/installed')) {
    throw new RuntimeException('Expected the disposable Compose site');
}
if ((int)get_config('local_revisioningest', 'version') !== 2026110702) {
    throw new RuntimeException('Unexpected revision ingestion plugin version');
}
\core\session\manager::set_user(get_admin());
$manifestpath = '/demo/state/manifest.json';
if (file_exists($manifestpath)) {
    $manifest = json_decode(file_get_contents($manifestpath), true, 512, JSON_THROW_ON_ERROR);
    if (!$DB->record_exists('course', ['id' => $manifest['course_id'], 'shortname' => 'REVISION_STUDENT_VIEW']) ||
            !is_file('/demo/state/token.txt')) {
        throw new RuntimeException('Demo state does not match the installed site. See docs/setup.md.');
    }
    echo "Preserving existing course and bindings.\n";
    exit;
}
if ($DB->count_records('course') !== 1 || $DB->record_exists('user', ['username' => 'task2a'])) {
    throw new RuntimeException('Expected an empty demo. Check for partial setup in docs/setup.md.');
}

$credentials = json_decode(file_get_contents('/demo/state/credentials.json'), true, 512, JSON_THROW_ON_ERROR);
set_config('enablewebservices', 1);
set_config('webserviceprotocols', 'rest');
set_config('forcelogin', 1);
foreach (['task2a' => 'Student A', 'task2b' => 'Student B', 'task2connector' => 'Connector'] as $name => $label) {
    $id = user_create_user((object)[
        'username' => $name, 'password' => $credentials[$name], 'auth' => 'manual',
        'confirmed' => 1, 'firstname' => 'Synthetic', 'lastname' => $label,
        'email' => $name . '@demo.invalid', 'mnethostid' => $CFG->mnet_localhost_id,
        'lang' => 'en', 'timezone' => $CFG->timezone,
    ]);
    if ($name === 'task2connector') {
        $connectorid = $id;
    }
}
$system = context_system::instance();
$transport = create_role('Demo REST transport', 'demorest', 'REST access for the connector');
assign_capability('webservice/rest:use', CAP_ALLOW, $transport, $system->id, true);
role_assign($transport, $connectorid, $system->id);
$role = create_role('Demo connector', 'task2connector', 'Exchange synthetic feedback in the demo course');
foreach (['moodle/course:view', 'mod/assign:view', 'local/revisioningest:exchange'] as $capability) {
    assign_capability($capability, CAP_ALLOW, $role, $system->id, true);
}
$manifest = create_student_course('/demo/experiments/moodle-comments/fixtures');

$manager = new webservice();
$serviceid = $manager->add_external_service((object)[
    'name' => 'Demo revision exchange', 'shortname' => 'revisioningest', 'enabled' => 1,
    'restrictedusers' => 1, 'requiredcapability' => '', 'downloadfiles' => 0, 'uploadfiles' => 0,
]);
foreach (['local_revisioningest_put', 'local_revisioningest_verify'] as $function) {
    $manager->add_external_function_to_service($function, $serviceid);
}
$manager->add_ws_authorised_user((object)[
    'externalserviceid' => $serviceid, 'userid' => $connectorid, 'validuntil' => 0, 'iprestriction' => '',
]);
$service = $DB->get_record('external_services', ['id' => $serviceid], '*', MUST_EXIST);
$token = external_generate_token(EXTERNAL_TOKEN_PERMANENT, $service, $connectorid, $system);
file_put_contents('/demo/state/token.txt', $token);
file_put_contents($manifestpath, json_encode($manifest, JSON_PRETTY_PRINT | JSON_THROW_ON_ERROR));
echo "Created the demo course, connector and five synthetic submissions.\n";
