<?php
namespace local_revisioningest;
defined('MOODLE_INTERNAL') || die();

/** Point-in-time revision check; callers perform authorization. */
class revision {
    /** Return current/stale/unresolved; never authorize here. */
    public static function check($e, $cm, $context) {
        global $CFG, $DB;
        require_once($CFG->dirroot . '/mod/assign/locallib.php');
        $i = $e['identity'];
        if ((int)$cm->course !== $i['course_id'] || (int)$cm->instance !== $i['assignment_id']) { return 'stale'; }
        $course = get_course($cm->course);
        $assign = new \assign($context, $cm, $course);
        $instance = $assign->get_instance();
        if ((int)$instance->grade !== 0 || !empty($instance->teamsubmission)) { return 'unresolved'; }
        $sub = $assign->get_user_submission($i['user_id'], false, $i['attempt_number']);
        if (!$sub) { return 'unresolved'; }
        if ((int)$sub->id !== $i['submission_id'] || (int)$sub->userid !== $i['user_id'] ||
                (int)$sub->attemptnumber !== $i['attempt_number'] || (int)$sub->timemodified !== $i['modified_at']) { return 'stale'; }
        $files = get_file_storage()->get_area_files($context->id, 'assignsubmission_file', 'submission_files', $sub->id, 'filename ASC', false);
        $sources = [];
        foreach ($files as $file) {
            if (substr($file->get_filename(), -4) !== '.pde') { continue; }
            // Duplicate names in different directories would make the original ordering ambiguous.
            $name = $file->get_filename();
            if (array_key_exists($name, $sources)) { return 'unresolved'; }
            $content = $file->get_content();
            if (!mb_check_encoding($content, 'UTF-8')) { return 'unresolved'; }
            $sources[$name] = $content;
        }
        if (!$sources) { return 'unresolved'; }
        ksort($sources, SORT_STRING);
        return hash_equals($e['content_hash'], hash('sha256', implode("\n", $sources))) ? 'current' : 'stale';
    }
}
