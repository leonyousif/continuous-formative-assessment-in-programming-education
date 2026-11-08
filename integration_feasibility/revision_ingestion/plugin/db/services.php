<?php
defined('MOODLE_INTERNAL') || die();
$functions = [
    'local_revisioningest_put' => [
        'classname' => 'local_revisioningest\\external', 'methodname' => 'put',
        'description' => 'Store a revision-bound analysis result.', 'type' => 'write',
        'capabilities' => 'local/revisioningest:exchange',
    ],
    'local_revisioningest_verify' => [
        'classname' => 'local_revisioningest\\external', 'methodname' => 'verify',
        'description' => 'Verify and retrieve a stored analysis result.', 'type' => 'read',
        'capabilities' => 'local/revisioningest:exchange',
    ],
];
