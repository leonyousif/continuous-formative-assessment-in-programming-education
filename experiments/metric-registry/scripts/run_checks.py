"""Repeat checks using preserved captures; never recapture or overwrite baseline."""
import argparse
import os
import subprocess
import sys

from capture_inputs import ROOT, write_json
from run_output import run_dir


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--full', action='store_true', help='Also check the original calculator and 102 external files')
    args = parser.parse_args()
    run = run_dir()
    env = dict(os.environ, REGISTRY_RUN_ID=run.name)
    commands = [
        ('unit-tests', ['-m', 'unittest', 'discover', '-s', 'tests', '-v']),
        ('baseline-demo', ['-m', 'prototype.demo']),
        ('extended-demo', ['-m', 'prototype.demo', '--extended']),
        ('verification', ['-m', 'scripts.verify'] + (['--full'] if args.full else [])),
        ('benchmark', ['-m', 'scripts.benchmark']),
    ]
    results = []
    for name, arguments in commands:
        process = subprocess.run([sys.executable, '-B', *arguments], cwd=ROOT, env=env, capture_output=True, text=True)
        log = process.stdout + process.stderr
        (run / f'{name}.log').write_text(log, encoding='utf-8')
        results.append({'check': name, 'exit_code': process.returncode})
        write_json(run / 'checks.json', results)
        print(log, end='')
        if process.returncode:
            raise SystemExit(process.returncode)


if __name__ == '__main__':
    main()
