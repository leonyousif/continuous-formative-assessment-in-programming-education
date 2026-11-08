<?php
defined('MOODLE_INTERNAL') || die();
$capabilities = [
    'local/revisioningest:exchange' => [
        'riskbitmask' => RISK_PERSONAL | RISK_DATALOSS,
        'captype' => 'write', 'contextlevel' => CONTEXT_MODULE,
        'archetypes' => [],
    ],
];
