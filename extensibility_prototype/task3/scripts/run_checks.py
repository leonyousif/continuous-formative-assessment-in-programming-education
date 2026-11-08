"""Repeat checks using preserved captures; never recapture or overwrite baseline."""
import subprocess
import sys

from capture_inputs import ROOT, write_json


def main():
    commands = [
        ('unit-tests', ['-m', 'unittest', 'discover', '-s', 'tests', '-v']),
        ('baseline-demo', ['-m', 'prototype.demo']),
        ('extended-demo', ['-m', 'prototype.demo', '--extended']),
        ('verification', ['-m', 'scripts.verify']),
        ('benchmark', ['-m', 'scripts.benchmark']),
    ]
    results = []
    for name, arguments in commands:
        process = subprocess.run([sys.executable, '-B', *arguments], cwd=ROOT, capture_output=True, text=True)
        log = process.stdout + process.stderr
        (ROOT / f'evidence/{name}.log').write_text(log, encoding='utf-8')
        results.append({'check': name, 'exit_code': process.returncode})
        write_json(ROOT / 'evidence/checks.json', results)
        print(log, end='')
        if process.returncode:
            raise SystemExit(process.returncode)


if __name__ == '__main__':
    main()
