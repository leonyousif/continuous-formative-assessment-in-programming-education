"""Check local Markdown links, images and simple heading anchors in tracked files."""
from pathlib import Path
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r'\]\(([^)]+)\)')


def anchors(text):
    for title in re.findall(r'^#+ (.+)', text, re.MULTILINE):
        yield re.sub(r'[^\w -]', '', title.lower()).strip().replace(' ', '-')


def main():
    paths = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT)
    files = set(paths.decode('utf-8').rstrip('\0').split('\0'))
    docs = {p: (ROOT / p).read_text(encoding='utf-8') for p in files if p.endswith('.md')}
    checked = 0
    errors = 0
    for page, text in sorted(docs.items()):
        for match in LINK.finditer(text):
            link = urlsplit(match[1])
            if link.scheme or link.netloc:
                continue
            checked += 1
            target = page
            if link.path:
                target = posixpath.normpath(posixpath.join(posixpath.dirname(page), unquote(link.path)))
            exists = target in files or any(p.startswith(target + '/') for p in files)
            if link.fragment and target in docs:
                exists = unquote(link.fragment) in anchors(docs[target])
            if not exists:
                line = text.count('\n', 0, match.start()) + 1
                print(f'{page}:{line}: unresolved link {match[1]}', file=sys.stderr)
                errors += 1
    print(f'Checked {checked} internal links and images, {errors} unresolved.')
    return int(errors > 0)


if __name__ == '__main__':
    sys.exit(main())
