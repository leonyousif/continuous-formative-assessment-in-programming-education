"""Task-local experiment: trusted bindings, fresh results, Moodle feedback comments.

This is a single-writer proof of feasibility, not an atomic production connector.
Tokens are sent in POST bodies and are never included in evidence output.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from functools import cache
import uuid
from html import escape
import json
from pathlib import Path
from urllib.parse import urlencode, urlparse
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]
STATES = {
    "waiting": "Waiting for scheduled run",
    "processing": "Processing",
    "available": "Available feedback",
    "error": "Processing error — results are provisional",
}


@cache
def run_dir():
    folder = ROOT.parents[1] / "runs" / f"comments-{uuid.uuid4().hex}"
    folder.mkdir(parents=True)
    print(f"Comments run: {folder}")
    return folder


class Rejected(ValueError):
    pass


class RemoteError(RuntimeError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise RemoteError("Unexpected HTTP redirect")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def flatten(value, prefix=""):
    if isinstance(value, dict):
        for key, item in value.items():
            yield from flatten(item, f"{prefix}[{key}]" if prefix else key)
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from flatten(item, f"{prefix}[{index}]")
    else:
        yield prefix, int(value) if isinstance(value, bool) else value


def feedback_text(value):
    parts = []
    if isinstance(value, dict):
        if isinstance(value.get("text"), str):
            parts.append(value["text"])
        for key, item in value.items():
            if key != "text":
                parts.extend(feedback_text(item))
    elif isinstance(value, list):
        for item in value:
            parts.extend(feedback_text(item))
    return parts


class Moodle:
    def __init__(self, token, base="http://localhost:8080"):
        origin = urlparse(base)
        if origin.scheme != "http" or origin.hostname not in {"localhost", "127.0.0.1"} or origin.port != 8080:
            raise Rejected("Only the local task2 Moodle instance is allowed")
        self.base, self.token = base.rstrip("/"), token
        self.opener = build_opener(NoRedirect())

    def post(self, url, fields):
        if urlparse(url).netloc != urlparse(self.base).netloc:
            raise Rejected("Cross-origin request rejected")
        data = urlencode(list(flatten(fields))).encode()
        request = Request(url, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})
        try:
            with self.opener.open(request, timeout=20) as response:
                return response.read()
        except URLError as exc:
            raise RemoteError("Local Moodle request failed") from exc

    def call(self, function, **fields):
        raw = self.post(self.base + "/webservice/rest/server.php", {
            "wstoken": self.token, "moodlewsrestformat": "json", "wsfunction": function, **fields,
        })
        try:
            result = json.loads(raw)
        except ValueError as exc:
            raise RemoteError("Moodle returned a non-JSON response") from exc
        if isinstance(result, dict) and "exception" in result:
            raise RemoteError(result.get("errorcode", "moodle_exception"))
        return result

    def status(self, identity):
        return self.call("mod_assign_get_submission_status", assignid=identity["assignment_id"], userid=identity["user_id"])

    def source_hash(self, submission):
        files = []
        for plugin in submission.get("plugins", []):
            if plugin.get("type") != "file":
                continue
            for area in plugin.get("fileareas", []):
                files.extend(area.get("files", []))
        files = sorted((item for item in files if item.get("filename", "").endswith(".pde")), key=lambda item: item["filename"])
        if not files:
            raise Rejected("Moodle submission has no Processing files")
        content = []
        for file in files:
            url = file["fileurl"].replace("/pluginfile.php/", "/webservice/pluginfile.php/")
            url = url.replace("/webservice/webservice/", "/webservice/")
            content.append(self.post(url, {"token": self.token}).decode("utf-8", errors="replace"))
        # Same file ordering and concatenation used by Majordomo's compute_content_hash.
        return hashlib.sha256("\n".join(content).encode()).hexdigest()


def attempt_record(status, identity):
    latest = status.get("lastattempt", {}).get("submission")
    if latest and latest["id"] == identity["submission_id"] and latest["attemptnumber"] == identity["attempt_number"]:
        return latest, status.get("feedback", {})
    for previous in status.get("previousattempts", []):
        submission = previous.get("submission", {})
        if submission.get("id") == identity["submission_id"] and previous["attemptnumber"] == identity["attempt_number"]:
            return submission, previous.get("feedbackplugins", [])
    raise Rejected("Specified Moodle submission and attempt do not exist")


def make_envelope(manifest, binding_key, state):
    binding = manifest["bindings"][binding_key]
    result = load_json(ROOT / "evidence/analysis" / f"{binding['fixture']}.majordomo.json")
    return {"schema_version": 1, "binding_key": binding_key, "identity": binding["identity"], "state": state, "result": result}


def validate(envelope, manifest):
    if envelope.get("schema_version") != 1 or envelope.get("state") not in STATES:
        raise Rejected("Unsupported envelope version or state")
    binding = manifest["bindings"].get(envelope.get("binding_key"))
    if not binding or envelope.get("identity") != binding["identity"]:
        raise Rejected("Identity does not match trusted local Moodle binding")
    result = envelope["result"]
    original = load_json(ROOT / "evidence/analysis" / f"{binding['fixture']}.majordomo.json")
    if result != original or result["content_hash"] != binding["content_hash"]:
        raise Rejected("Result or content hash does not match archived local analysis")
    if not set(result["rules"].values()) <= {"pass", "fail", "N/A"}:
        raise Rejected("Unknown rule outcome")
    if envelope["state"] == "available" and result["analysis_state"] != "available":
        raise Rejected("Incomplete analysis cannot be published as available feedback")
    return binding


def render_feedback(envelope):
    state, result = envelope["state"], envelope["result"]
    reference = digest(envelope)[:24]
    parts = [f"<h3>{escape(STATES[state])}</h3>",
             f"<p>Attempt {envelope['identity']['attempt_number'] + 1}. Automated formative feedback; no numeric grade.</p>"]
    if state == "waiting":
        parts.append("<p>Your submission is waiting for the next scheduled analysis run.</p>")
    elif state == "processing":
        parts.append("<p>Analysis is in progress. A check outcome is not yet available.</p>")
    else:
        if state == "error":
            parts.append("<p>Analysis could not complete. Any diagnostics below are provisional; N/A means not assessed.</p>")
        display = result["student_display"]
        rules = [rule for group in display["topic_results"].values() for rule in group]
        rules += display["pdps_results"] + display["out_of_scope_results"]
        parts.append("<table><thead><tr><th>Check</th><th>Outcome</th><th>Source lines</th><th>Rule guidance</th></tr></thead><tbody>")
        for rule in rules:
            name, outcome = rule["rule_name"], rule["result"]
            lines = result["matches"].get(name, [])
            if not lines:
                lines = [entry["line"] for entry in result["violations"].get(name, []) if "line" in entry]
            guidance = rule.get("feedback", "") if outcome in {"pass", "fail"} else "Not assessed."
            parts.append("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in (name, outcome, ", ".join(map(str, lines)), guidance)) + "</tr>")
        parts.append("</tbody></table>")
        if state == "available":
            parts.append("<h4>Source code metrics</h4><ul>")
            parts.extend(f"<li>{escape(name)}: {escape(str(value))}</li>" for name, value in sorted(result["metrics"].items()))
            parts.append("</ul>")
        else:
            parts.append(f"<p>Checks not assessed in source result: {list(result['rules'].values()).count('N/A')}.</p>")
    parts.append(f"<p>Source: Majordomo {escape(result['majordomo_version'])}, Zita {escape(result['zita_version'])}. Rule guidance is separate from generated explanations; no LLM explanation was requested.</p>")
    parts.append(f"<p>Local test record: {reference}</p>")
    return "\n".join(parts), reference


def publish(client, envelope, manifest):
    binding = validate(envelope, manifest)
    identity = envelope["identity"]
    metadata = client.call("mod_assign_get_assignments", courseids=[identity["course_id"]])
    assignments = [a for course in metadata.get("courses", []) for a in course.get("assignments", [])]
    assignment = next((a for a in assignments if a["id"] == identity["assignment_id"] and a["cmid"] == identity["course_module_id"]), None)
    if assignment is None:
        raise Rejected("Live Moodle assessment metadata disagrees with binding")
    if assignment.get("grade") != 0:
        raise Rejected("This experiment requires numeric grading to be disabled")
    status = client.status(identity)
    submission, feedback = attempt_record(status, identity)
    if submission["userid"] != identity["user_id"] or submission["timemodified"] != identity["modified_at"]:
        raise Rejected("Submission identity or revision has changed")
    if client.source_hash(submission) != binding["content_hash"]:
        raise Rejected("Live Moodle content hash has changed")
    html, reference = render_feedback(envelope)
    already_present = any(reference in text for text in feedback_text(feedback))
    if not already_present:
        client.call("mod_assign_save_grade", assignmentid=identity["assignment_id"], userid=identity["user_id"],
                    grade=-1, attemptnumber=identity["attempt_number"], addattempt=False, workflowstate="", applytoall=False,
                    plugindata={"assignfeedbackcomments_editor": {"text": html, "format": 1}})
    after = client.status(identity)
    _, saved_feedback = attempt_record(after, identity)
    saved_texts = [text for text in feedback_text(saved_feedback) if reference in text]
    if not saved_texts:
        raise RemoteError("Feedback was not visible when read back")
    if not any(STATES[envelope["state"]] in text for text in saved_texts):
        raise RemoteError("The read-back feedback did not preserve the processing-state label")
    receipt = {"reference": reference, "state": envelope["state"], "idempotent": already_present,
               "binding": envelope["binding_key"], "identity": identity,
               "source_content_hash": binding["content_hash"],
               "verified_at_utc": datetime.now(timezone.utc).isoformat()}
    evidence = run_dir() / "deliveries"
    evidence.mkdir(exist_ok=True)
    (evidence / f"{reference}.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
    (evidence / f"{reference}.html").write_text("\n".join(saved_texts), encoding="utf-8")
    return receipt
