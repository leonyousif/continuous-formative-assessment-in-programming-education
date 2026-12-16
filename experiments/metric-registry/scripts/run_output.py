"""One ignored registry directory per command, shared with its child processes."""
from functools import cache
import os
from pathlib import Path
import re
import uuid

RUNS = Path(__file__).resolve().parents[3] / 'runs'


@cache
def run_dir():
    parent_id = os.environ.get('REGISTRY_RUN_ID')
    if parent_id:
        if not re.fullmatch(r'registry-[0-9a-f]{32}', parent_id):
            raise ValueError('Invalid registry run ID')
        folder = RUNS / parent_id
        if not folder.is_dir() or folder.resolve().parent != RUNS.resolve():
            raise ValueError('Missing or invalid registry run directory')
        return folder
    folder = RUNS / f'registry-{uuid.uuid4().hex}'
    folder.mkdir(parents=True)
    print(f'Registry run: {folder}', flush=True)
    return folder
