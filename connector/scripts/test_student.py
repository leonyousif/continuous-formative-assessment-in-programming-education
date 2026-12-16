"""Exercise the student page using Moodle login sessions and captured source results."""
import html
import hashlib
import http.cookiejar
import json
import platform
import re
import sys
import uuid
from datetime import datetime, timezone
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPCookieProcessor, ProxyHandler

from connector import ROOT, RUNS, TASK2

BASE = 'http://localhost:8081'
manifest = json.loads((ROOT / 'runtime/student-manifest.json').read_text(encoding='utf-8'))
password = json.loads((ROOT / 'runtime/credentials.json').read_text(encoding='utf-8'))['users']


class Page(HTMLParser):
    def __init__(self, source):
        super().__init__()
        self.inputs = {}
        self.rules = []
        self.rule_text = {}
        self.active_rule = None
        self.links = []
        self.active_attempts = []
        self.text = []
        self.feed(source)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'input' and attrs.get('name'):
            self.inputs[attrs['name']] = attrs.get('value', '')
        if tag == 'li' and attrs.get('data-rule'):
            self.rules.append(attrs['data-rule'])
            self.active_rule = attrs['data-rule']
            self.rule_text[self.active_rule] = []
        if tag == 'a' and attrs.get('href'):
            self.links.append(attrs['href'])
            link = urlsplit(attrs['href'])
            if link.path == '/local/revisioningest/student.php' and attrs.get('aria-current') == 'page':
                self.active_attempts.append(parse_qs(link.query))

    def handle_data(self, data):
        self.text.append(data)
        if self.active_rule:
            self.rule_text[self.active_rule].append(data)

    def handle_endtag(self, tag):
        if tag == 'li' and self.active_rule:
            self.active_rule = None


class MainExcerpt(HTMLParser):
    """Retain only the rendered main region's safe structural markup and text."""

    allowed = {'h2', 'h3', 'p', 'ul', 'li', 'strong', 'a', 'div'}

    def __init__(self, source):
        super().__init__()
        self.parts = []
        self.depth = 0
        self.done = False
        self.skip = None
        self.feed(source)
        assert self.done and self.parts, 'Missing Moodle main region'

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if not self.depth and not self.done and tag == 'div' and attrs.get('role') == 'main':
            self.depth = 1
            return
        if not self.depth or self.skip:
            return
        if tag in {'script', 'style', 'form', 'nav'}:
            self.skip = tag
            return
        if tag == 'div':
            self.depth += 1
        if tag in self.allowed:
            keep = {}
            if tag == 'li' and re.fullmatch(r'[\w.-]+', attrs.get('data-rule') or ''):
                keep['data-rule'] = attrs['data-rule']
            if tag == 'a' and attrs.get('aria-current') == 'page':
                keep['aria-current'] = 'page'
            if tag == 'div' and attrs.get('role') == 'alert':
                keep['role'] = 'alert'
            attributes = ''.join(f' {name}="{html.escape(value)}"' for name, value in keep.items())
            self.parts.append(f'<{tag}{attributes}>')

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip:
                self.skip = None
            return
        if not self.depth:
            return
        if tag == 'div':
            self.depth -= 1
            if not self.depth:
                self.done = True
                return
        if tag in self.allowed:
            self.parts.append(f'</{tag}>')

    def handle_data(self, data):
        if self.depth and not self.skip:
            self.parts.append(html.escape(data))


class StudentEvidence:
    def __init__(self, suite):
        self.run_id = uuid.uuid4().hex
        self.folder = RUNS / f'{suite}-{self.run_id}'
        self.report = {
            'run_id': self.run_id, 'command': f'python -B scripts/{suite}.py',
            'started_at_utc': datetime.now(timezone.utc).isoformat(),
            'environment': {'platform': platform.system(), 'python': sys.version.split()[0],
                            'url': BASE, 'course_id': manifest['course_id'],
                            'student_manifest_sha256': hashlib.sha256((ROOT / 'runtime/student-manifest.json').read_bytes()).hexdigest(),
                            'installed_student_page_sha256': hashlib.sha256(
                                (ROOT / 'runtime/moodle/public/local/revisioningest/student.php').read_bytes()).hexdigest()},
            'checks': [], 'captures': {}, 'failures': [],
        }

    def __enter__(self):
        self.folder.mkdir(parents=True)
        return self

    def __exit__(self, exc_type, error, traceback):
        if exc_type:
            self.report['failures'].append({'type': exc_type.__name__, 'message': str(error)})
        self.report['count'] = len(self.report['checks'])
        self.report['finished_at_utc'] = datetime.now(timezone.utc).isoformat()
        (self.folder / 'results.json').write_text(json.dumps(self.report, indent=2) + '\n', encoding='utf-8')
        print(json.dumps({'evidence': str(self.folder), 'count': self.report['count']}, indent=2))

    def record(self, name, **details):
        self.report['checks'].append({'name': name, 'passed': True, **details})

    def capture(self, name, body):
        content = ''.join(MainExcerpt(body).parts)
        excerpt = (f'<!doctype html>\n<html lang="en"><meta charset="utf-8">'
                   f'<title>{name}</title><main>{content}</main></html>\n')
        filename = name + '.html'
        (self.folder / filename).write_bytes(excerpt.encode('utf-8'))
        self.report['captures'][name] = {'file': filename, 'sha256': hashlib.sha256(excerpt.encode()).hexdigest()}


def session(username=None):
    opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(http.cookiejar.CookieJar()))
    if username:
        page = Page(opener.open(BASE + '/login/index.php', timeout=30).read().decode('utf-8'))
        data = urlencode({'username': username, 'password': password, 'logintoken': page.inputs['logintoken']}).encode()
        opener.open(Request(BASE + '/login/index.php', data=data), timeout=30).read()
    return opener


def get(opener, path):
    with opener.open(BASE + path, timeout=30) as response:
        return response.geturl(), response.read().decode('utf-8')


def source_rules(fixture):
    source = json.loads((TASK2 / 'evidence/analysis' / (fixture + '.majordomo.json')).read_text(encoding='utf-8'))
    display = source['student_display']
    rules = [r for group in display['topic_results'].values() for r in group]
    rules += display['pdps_results'] + display['out_of_scope_results']
    return source, rules


def run(evidence):
    a, b, outsider, anonymous = session('task2a'), session('task2b'), session('task2outsider'), session()
    for name, binding in manifest['bindings'].items():
        i = binding['identity']
        opener = a if name.startswith('a') else b
        _, body = get(opener, f"/local/revisioningest/student.php?id={i['course_module_id']}&attempt={i['attempt_number']}")
        page = Page(body)
        source, rules = source_rules(binding['fixture'])
        assert page.active_attempts == [{'id': [str(i['course_module_id'])], 'attempt': [str(i['attempt_number'])]}]
        assert sorted(page.rules) == sorted(r['rule_name'] for r in rules), (name, len(page.rules), len(rules))
        text = ' '.join(page.text)
        for rule in rules:
            detail = ' '.join(page.rule_text[rule['rule_name']])
            assert rule['description'] in detail, (name, rule['rule_name'], 'description')
            label = {'pass': 'Pass:', 'fail': 'Fail:', 'N/A': 'Not assessed:'}[rule['result']]
            assert label in detail, (name, rule['rule_name'], 'outcome')
            if rule['result'] != 'N/A':
                assert rule['feedback'] in detail, (name, rule['rule_name'], 'guidance')
            lines = source['matches'].get(rule['rule_name'], [])
            if not lines:
                lines = [v['line'] for v in source['violations'].get(rule['rule_name'], []) if 'line' in v]
            if lines:
                assert 'Source lines: ' + ', '.join(map(str, lines)) in detail, (name, rule['rule_name'], 'lines')
        # Exact row-set equality above catches hidden rule rows. Some visible descriptions
        # legitimately mention other rule names, so substring matching is not valid here.
        if source['analysis_state'] == 'error':
            assert 'provisional' in text and 'Source code measurements' not in text
        else:
            for metric, value in source['metrics'].items():
                assert f"{metric.replace('_', ' ')}: {value}" in text, (name, metric)
        evidence.record(name, identity=i, source_sha256=binding['content_hash'], state=source['analysis_state'],
                        visible_rules=page.rules, displayed_metrics=source['metrics'] if source['analysis_state'] == 'available' else {})
        if name in {'a1_main', 'a2_main', 'invalid_other'}:
            evidence.capture(name, body)
    main = manifest['bindings']['a1_main']['identity']['course_module_id']
    _, assignment = get(a, f'/mod/assign/view.php?id={main}')
    assert any(urlsplit(link).path == '/local/revisioningest/student.php' and
               parse_qs(urlsplit(link).query).get('id') == [str(main)] for link in Page(assignment).links)
    evidence.record('assignment navigation targets the current assignment', cmid=main)
    _, default = get(a, f'/local/revisioningest/student.php?id={main}')
    default_page = Page(default)
    _, a2_rules = source_rules('a2')
    assert default_page.active_attempts == [{'id': [str(main)], 'attempt': ['1']}]
    assert sorted(default_page.rules) == sorted(rule['rule_name'] for rule in a2_rules)
    assert 'Attempt 2' in default_page.text and 'Attempt 1' in default_page.text
    evidence.record('Attempt 2 is active by default with a2 feedback', active_attempt=2, visible_rules=default_page.rules)
    evidence.capture('a2_default', default)
    for opener, label in [(outsider, 'unenrolled'), (anonymous, 'anonymous')]:
        url, body = get(opener, f'/local/revisioningest/student.php?id={main}')
        assert 'data-rule=' not in body, label
        assert 'Source code measurements' not in body
        evidence.record(label + ' denied feedback', final_path=urlsplit(url).path)
    # A user/record query parameter is ignored: the server uses the session identity.
    owner = manifest['bindings']['a1_main']['identity']['user_id']
    _, body = get(b, f'/local/revisioningest/student.php?id={main}&userid={owner}&attempt=1')
    assert 'Attempt 2' not in body and 'data-rule=' not in body
    evidence.record('another student cannot select an owner attempt')
    _, body = get(b, f'/local/revisioningest/student.php?id={main}&userid={owner}&attempt=0')
    _, brules = source_rules('b1')
    assert sorted(Page(body).rules) == sorted(rule['rule_name'] for rule in brules)
    evidence.record('same attempt number remains bound to the logged-in student')


if __name__ == '__main__':
    with StudentEvidence('test_student') as evidence:
        run(evidence)
