<?php
$moodleroot = getenv('TASK2_MOODLE_ROOT') ?: '/var/www/moodle';
$argv = [
    $moodleroot . '/admin/cli/install_database.php',
    '--agree-license', '--lang=en', '--adminuser=task2admin',
    '--adminpass=' . getenv('TASK2_ADMIN_PASSWORD'),
    '--adminemail=admin@task2.invalid',
    '--fullname=Thesis A Local Connector Test', '--shortname=TASK2',
];
$argc = count($argv);
$_SERVER['argv'] = $argv;
$_SERVER['argc'] = $argc;
require($moodleroot . '/admin/cli/install_database.php');
