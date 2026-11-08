"""Static generated-HTML checks; these do not claim browser visual verification."""
from html.parser import HTMLParser
import unittest

from prototype.demo import build_registry, document, render_record, scenarios


class Structure(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack = []
        self.errors = []
        self.metrics = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        if tag not in {'meta', 'br', 'hr', 'img', 'input', 'link', 'wbr'}:
            self.stack.append(tag)
        attributes = dict(attrs)
        if 'data-metric' in attributes:
            self.metrics.append(attributes['data-metric'])
        if tag in {'script', 'iframe', 'object'} or any(key.startswith('on') for key in attributes):
            self.errors.append(f'Unexpected executable markup: {tag}')

    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f'Mismatched closing tag: {tag}')
        else:
            self.stack.pop()

    def handle_data(self, data):
        self.text.append(data)


class HtmlTests(unittest.TestCase):
    def test_generated_documents_balanced(self):
        for extended in (False, True):
            registry, entries = build_registry(extended)
            records = [render_record(label, context, registry, entries)[0] for label, context in scenarios()]
            parser = Structure()
            parser.feed(document('Static verification', '\n'.join(records)))
            self.assertEqual(parser.errors, [])
            self.assertEqual(parser.stack, [])
            self.assertEqual(len(parser.metrics), 7 * len(entries))

    def test_state_and_association_text(self):
        registry, entries = build_registry(True)
        for label, context in scenarios():
            html, observations = render_record(label, context, registry, entries)
            self.assertIn(f'attempt {context.identity["attempt_number"] + 1}', html)
            self.assertIn(context.content_hash, html)
            self.assertIn(context.source_result_ref, html)
            self.assertIn('Units:', html)
            self.assertIn('Counting basis:', html)
            if context.state in {'waiting', 'processing'}:
                self.assertTrue(all(o['value'] is None for o in observations))
            elif context.state == 'error':
                self.assertIn('provisional', html)


if __name__ == '__main__':
    unittest.main()
