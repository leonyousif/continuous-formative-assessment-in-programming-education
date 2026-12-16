<?php
define('CLI_SCRIPT', true);
require(getenv('REVISION_MOODLE_ROOT') . '/config.php');
require_once($CFG->dirroot . '/webservice/lib.php');
require_once($CFG->dirroot . '/lib/externallib.php');
if ($CFG->wwwroot !== 'http://localhost:8081' || $CFG->dboptions['dbport'] != 55433) {
    throw new RuntimeException('Refusing to configure a non-isolated site');
}
\core\session\manager::set_user(get_admin());
$system = context_system::instance();
$role = $DB->get_field('role', 'id', ['shortname' => 'task2connector'], MUST_EXIST);
assign_capability('local/revisioningest:exchange', CAP_ALLOW, $role, context_course::instance(2)->id, true);
$viewcourse = $DB->get_field('course', 'id', ['shortname' => 'REVISION_STUDENT_VIEW']);
if ($viewcourse) {
    assign_capability('local/revisioningest:exchange', CAP_ALLOW, $role, context_course::instance($viewcourse)->id, true);
}
$manager = new webservice();
$service = $DB->get_record('external_services', ['shortname' => 'revisioningest']);
if (!$service) {
    $id = $manager->add_external_service((object)['name' => 'Revision ingestion test', 'shortname' => 'revisioningest',
        'enabled' => 1, 'restrictedusers' => 1, 'requiredcapability' => '', 'downloadfiles' => 0, 'uploadfiles' => 0]);
    foreach (['local_revisioningest_put', 'local_revisioningest_verify'] as $function) {
        $manager->add_external_function_to_service($function, $id);
    }
    $service = $DB->get_record('external_services', ['id' => $id], '*', MUST_EXIST);
}
// Give test principals transport access so the plugin's own capability checks are exercised.
foreach (['task2connector' => 'token.txt', 'task2a' => 'student-token.txt', 'task2outsider' => 'outsider-token.txt',
        '@admin' => 'admin-token.txt'] as $username => $filename) {
    $user = $username === '@admin' ? get_admin() : $DB->get_record('user', ['username' => $username], '*', MUST_EXIST);
    if (!$DB->record_exists('external_services_users', ['externalserviceid' => $service->id, 'userid' => $user->id])) {
        $manager->add_ws_authorised_user((object)['externalserviceid' => $service->id, 'userid' => $user->id, 'validuntil' => 0, 'iprestriction' => '']);
    }
    $token = $DB->get_record('external_tokens', ['externalserviceid' => $service->id, 'userid' => $user->id]);
    $value = $token ? $token->token : external_generate_token(EXTERNAL_TOKEN_PERMANENT, $service, $user->id, $system);
    file_put_contents(dirname(__DIR__) . '/runtime/' . $filename, $value);
}
echo "Restricted service configured.\n";
