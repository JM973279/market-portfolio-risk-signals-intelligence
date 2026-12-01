"""Rebuild dependent artifacts from committed inputs only; never collect providers.

python3 -m qsignals.recalculate [--force]
The manifest records input/output hashes, so unchanged inputs skip computation.
All outputs are restored if any builder fails; source data and models are read-only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = 'frontend/public/data/derived-status.json'


@dataclass(frozen=True)
class Task:
    name: str
    module: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    args: tuple[str, ...] = ()


TASKS = (
    Task('operational', 'qsignals.export_frontend',
         ('data/input/*_scores.csv', 'data/input/operational/*.json', 'data/input/collection_status.json'),
         ('frontend/public/data/operational-markets.json',)),
    Task('event_diagnostics', 'qsignals.diagnose',
         ('data/input/korea_scores.csv', 'data/input/provenance.json', 'data/input/kospi200_naver.xml',
          'data/calendar/*', 'data/events/kospi_2026_events.csv'),
         ('reports/event_diagnostics.csv', 'reports/event_diagnostics.md')),
    Task('signal_checks', 'qsignals.signal_checks',
         ('data/input/korea_scores.csv', 'data/input/provenance.json', 'data/input/overnight_*',
          'data/calendar/*', 'data/events/*', 'data/preopen/*'),
         ('reports/signal_checks.md',)),
    Task('preopen', 'qsignals.preopen_export',
         ('data/input/korea_scores.csv', 'data/input/overnight_*', 'data/calendar/*'),
         ('frontend/public/data/korea-preopen.json',)),
    Task('korea_scenarios', 'market_engine.scenarios.build_korea_library',
         ('frontend/public/data/global-markets.json', 'frontend/public/data/operational-markets.json',
          'market_engine/scenarios/korea_episodes.json'),
         ('frontend/public/data/korea-scenarios.json',), ('--market', 'korea')),
    Task('us_scenarios', 'market_engine.scenarios.build_korea_library',
         ('frontend/public/data/global-markets.json', 'frontend/public/data/operational-markets.json',
          'market_engine/scenarios/us_episodes.json'),
         ('frontend/public/data/us-scenarios.json',), ('--market', 'us')),
    Task('dashboard', 'qsignals.view',
         ('data/input/*_scores.csv', 'data/input/*provenance.json', 'reports/event_diagnostics.csv'),
         ('reports/dashboard.html',)),
)
CODE = ('qsignals/*.py', 'market_engine/scenarios/*.py')


def hashes(root, patterns):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for pattern in patterns for p in sorted(root.glob(pattern)) if p.is_file()}


def execute(task, root):
    subprocess.run([sys.executable, '-m', task.module, *task.args], cwd=root, check=True)


def rebuild(root=ROOT, tasks=TASKS, run=execute, force=False, verify=None):
    root = Path(root)
    manifest = root / MANIFEST
    old = json.loads(manifest.read_text()) if manifest.exists() else {}
    records, changed = {}, []
    outputs = {p for task in tasks for p in task.outputs} | {MANIFEST}
    if verify is not None:
        outputs.add('reports/calculation_validation.json')
    original = {p: (root / p).read_bytes() if (root / p).exists() else None for p in outputs}
    try:
        for task in tasks:
            inputs = hashes(root, (*task.inputs, *CODE))
            output_hashes = hashes(root, task.outputs)
            prior = old.get('tasks', {}).get(task.name, {})
            if (not force and prior.get('inputs') == inputs and prior.get('outputs') == output_hashes
                    and len(output_hashes) == len(task.outputs)):
                records[task.name] = prior
                print(f'{task.name}: unchanged inputs and verified outputs; skipped')
                continue
            run(task, root)
            output_hashes = hashes(root, task.outputs)
            if len(output_hashes) != len(task.outputs):
                raise ValueError(f'{task.name}: missing output after rebuild')
            records[task.name] = {'inputs': inputs, 'outputs': output_hashes}
            changed.append(task.name)
        if verify is not None:
            verify(root)  # failures roll back this batch, even when builders were skipped
        manifest.parent.mkdir(parents=True, exist_ok=True)
        manifest.write_text(json.dumps({'schema_version': 1, 'tasks': records}, indent=2, sort_keys=True) + '\n')
    except BaseException:
        for path, data in original.items():
            target = root / path
            if data is None:
                target.unlink(missing_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        raise
    return changed


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--force', action='store_true')
    parser.add_argument('--validation-out', type=Path, help='Retain an Actions evidence report even on failure')
    args = parser.parse_args(argv)
    def verify(root):
        from qsignals.independent_checks import validate, REPORT
        result = validate(root, out=args.validation_out)
        (root / REPORT).write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'rebuilt': rebuild(force=args.force, verify=verify), 'independent_checks': 'passed'}))


if __name__ == '__main__':
    main()
