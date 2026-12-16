<?php
// Synthetic isolated test only: the caller must restore the previous timestamp.
define('CLI_SCRIPT', true);
require(getenv('REVISION_MOODLE_ROOT') . '/config.php');
if ($CFG->wwwroot !== 'http://localhost:8081' || $CFG->dboptions['dbport'] != 55433) {
    throw new RuntimeException('Refusing a non-isolated site');
}
if (count($argv) !== 3 || !ctype_digit($argv[1]) || !ctype_digit($argv[2])) {
    throw new RuntimeException('Expected submission id and timestamp');
}
$DB->set_field('assign_submission', 'timemodified', (int)$argv[2], ['id' => (int)$argv[1]]);
