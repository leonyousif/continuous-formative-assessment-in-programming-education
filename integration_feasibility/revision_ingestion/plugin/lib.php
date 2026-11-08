<?php
defined('MOODLE_INTERNAL') || die();

/** Add an assignment-context link without changing Moodle core. */
function local_revisioningest_extend_settings_navigation($settings, $context) {
    $page = $settings->get_page();
    $cm = $page->cm;
    if (!$cm || $cm->modname !== 'assign' || $context->contextlevel !== CONTEXT_MODULE ||
            isguestuser() || !isloggedin() || !$cm->get_user_visible() ||
            !has_capability('mod/assign:view', $context) || !has_capability('mod/assign:submit', $context)) {
        return;
    }
    $node = $settings->find('modulesettings', \navigation_node::TYPE_SETTING);
    if (!$node) {
        $node = $settings->add(get_string('pluginadministration', 'assign'), null,
            \navigation_node::TYPE_SETTING, null, 'modulesettings');
    }
    $node->add(get_string('studentfeedback', 'local_revisioningest'),
        new \moodle_url('/local/revisioningest/student.php', ['id' => $cm->id]),
        \navigation_node::TYPE_SETTING, null, 'revisioningest_student');
}
