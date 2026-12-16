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
require_once(__DIR__ . '/student_course.php');
$manifest = create_student_course(dirname($root) . '/experiments/moodle-comments/fixtures');
file_put_contents($manifestpath, json_encode($manifest, JSON_PRETTY_PRINT | JSON_THROW_ON_ERROR));
echo "Separate synthetic student-view fixtures created.\n";
