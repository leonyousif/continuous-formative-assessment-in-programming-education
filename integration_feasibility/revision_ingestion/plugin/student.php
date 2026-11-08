<?php
require_once(__DIR__ . '/../../config.php');
require_once($CFG->dirroot . '/mod/assign/locallib.php');

$cmid = required_param('id', PARAM_INT);
$requested = optional_param('attempt', -1, PARAM_INT);
$cm = get_coursemodule_from_id('assign', $cmid, 0, false, MUST_EXIST);
$course = get_course($cm->course);
require_login($course, true, $cm);
if (isguestuser()) { throw new \moodle_exception('noguest'); }
$context = \context_module::instance($cm->id);
require_capability('mod/assign:view', $context);
require_capability('mod/assign:submit', $context);
$assignment = new \assign($context, $cm, $course);
$instance = $assignment->get_instance();
$PAGE->set_url(new \moodle_url('/local/revisioningest/student.php', ['id' => $cm->id]));
$PAGE->set_context($context);
$PAGE->set_cm($cm, $course);
$PAGE->set_title(get_string('studentfeedback', 'local_revisioningest'));
$PAGE->set_heading(format_string($course->fullname));
$PAGE->set_pagelayout('incourse');

echo $OUTPUT->header();
echo $OUTPUT->heading(get_string('studentfeedback', 'local_revisioningest'));
echo \html_writer::tag('p', s(format_string($instance->name)));
if ((int)$instance->grade !== 0 || !empty($instance->teamsubmission)) {
    echo $OUTPUT->notification(get_string('unsupported', 'local_revisioningest'), 'info');
} else if ($instance->markingworkflow && $assignment->get_grading_status($USER->id) !== ASSIGN_MARKING_WORKFLOW_STATE_RELEASED) {
    echo $OUTPUT->notification(get_string('unreleased', 'local_revisioningest'), 'info');
} else {
    $attempts = \local_revisioningest\student_view::attempts($instance->id, $USER->id);
    $selected = null;
    foreach ($attempts as $attempt) {
        if (($requested === -1 && $selected === null) || (int)$attempt->attemptnumber === $requested) {
            $selected = $attempt;
        }
    }
    if (!$attempts) {
        echo $OUTPUT->notification(get_string('noattempts', 'local_revisioningest'), 'info');
    } else if (!$selected) {
        echo $OUTPUT->notification(get_string('attemptunavailable', 'local_revisioningest'), 'info');
    } else {
        echo \html_writer::tag('h2', s(get_string('attempts', 'local_revisioningest')));
        echo \html_writer::start_tag('ul');
        foreach ($attempts as $attempt) {
            $label = get_string('attemptnumber', 'local_revisioningest', (int)$attempt->attemptnumber + 1);
            $url = new \moodle_url('/local/revisioningest/student.php', ['id' => $cm->id, 'attempt' => $attempt->attemptnumber]);
            $link = \html_writer::link($url, s($label), (int)$attempt->id === (int)$selected->id ? ['aria-current' => 'page'] : []);
            echo \html_writer::tag('li', $link);
        }
        echo \html_writer::end_tag('ul');
        echo \html_writer::tag('h2', s(get_string('attemptnumber', 'local_revisioningest', (int)$selected->attemptnumber + 1)));
        $result = \local_revisioningest\student_view::result($cm, $context, $selected, $USER->id);
        if ($result['status'] !== 'current') {
            echo $OUTPUT->notification(get_string('status_' . $result['status'], 'local_revisioningest'), 'info');
        } else {
            if ($result['data']['state'] === 'error') {
                echo $OUTPUT->notification(get_string('provisional', 'local_revisioningest'), 'warning');
            } else {
                echo \html_writer::tag('p', s(get_string('available', 'local_revisioningest')));
            }
            echo \html_writer::tag('p', s(get_string('checked', 'local_revisioningest')));
            foreach ($result['data']['display']['groups'] as $group => $rules) {
                echo \html_writer::tag('h3', s($group));
                echo \html_writer::start_tag('ul');
                foreach ($rules as $rule) {
                    $outcome = get_string('outcome_' . ($rule['outcome'] === 'N/A' ? 'na' : $rule['outcome']), 'local_revisioningest');
                    $text = \html_writer::tag('strong', s($outcome . ': ' . $rule['description']));
                    if ($rule['guidance'] !== '') { $text .= \html_writer::tag('p', s($rule['guidance'])); }
                    if ($rule['outcome'] === 'N/A') { $text .= \html_writer::tag('p', s(get_string('unknownreason', 'local_revisioningest'))); }
                    if ($rule['lines']) { $text .= \html_writer::tag('p', s(get_string('sourcelines', 'local_revisioningest', implode(', ', $rule['lines'])))); }
                    echo \html_writer::tag('li', $text, ['data-rule' => $rule['name']]);
                }
                echo \html_writer::end_tag('ul');
            }
            if ($result['data']['state'] === 'available' && $result['data']['display']['metrics']) {
                echo \html_writer::tag('h3', s(get_string('metrics', 'local_revisioningest')));
                echo \html_writer::tag('p', s(get_string('metricshelp', 'local_revisioningest')));
                echo \html_writer::start_tag('ul');
                foreach ($result['data']['display']['metrics'] as $name => $value) {
                    echo \html_writer::tag('li', s(str_replace('_', ' ', $name) . ': ' . $value));
                }
                echo \html_writer::end_tag('ul');
            }
        }
    }
}
echo $OUTPUT->footer();
