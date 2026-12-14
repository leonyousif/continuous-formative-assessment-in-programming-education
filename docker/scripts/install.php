<?php
// Keep the password out of the process command line and install logs.
if (PHP_SAPI !== 'cli') {
    exit(1);
}
$credentials = json_decode(file_get_contents('/demo/state/credentials.json'), true, 512, JSON_THROW_ON_ERROR);
$argv = [
    '/var/www/moodle/admin/cli/install_database.php',
    '--agree-license', '--lang=en', '--adminuser=demoadmin',
    '--adminpass=' . $credentials['demoadmin'], '--adminemail=admin@demo.invalid',
    '--fullname=Formative assessment demo', '--shortname=Demo',
];
$argc = count($argv);
$_SERVER['argv'] = $argv;
$_SERVER['argc'] = $argc;
require($argv[0]);
