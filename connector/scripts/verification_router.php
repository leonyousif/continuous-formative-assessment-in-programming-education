<?php
// PHP development-server router, outside public/. It serves ONLY Moodle's existing
// authenticated REST path. Two loopback workers emulate the configured :8081 front end.
// No authorization, REST function or Moodle core code is replaced here.
$root = dirname(__DIR__);
$directory = realpath(getenv('REVISION_INGEST_TEST_DIR') ?: '');
$allowed = realpath($root . '/runtime/verification');
if (PHP_SAPI !== 'cli-server' || !$directory || !$allowed ||
        !str_starts_with($directory . DIRECTORY_SEPARATOR, $allowed . DIRECTORY_SEPARATOR) ||
        ($_SERVER['REMOTE_ADDR'] ?? '') !== '127.0.0.1' ||
        ($_SERVER['HTTP_HOST'] ?? '') !== 'localhost:8081' ||
        ($_SERVER['REQUEST_METHOD'] ?? '') !== 'POST' ||
        ($_SERVER['REQUEST_URI'] ?? '') !== '/webservice/rest/server.php') {
    http_response_code(404);
    exit;
}
// Moodle checks SERVER_PORT separately from HTTP_HOST when constructing its URL.
$_SERVER['SERVER_PORT'] = '8081';
$_SERVER['SCRIPT_NAME'] = '/webservice/rest/server.php';
$_SERVER['SCRIPT_FILENAME'] = $root . '/runtime/moodle/public/webservice/rest/server.php';
chdir(dirname($_SERVER['SCRIPT_FILENAME']));
require($_SERVER['SCRIPT_FILENAME']);
