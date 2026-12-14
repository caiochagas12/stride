"""Reproducible coaching-policy evaluation with disposable synthetic histories."""
import argparse
import copy
import hashlib
import inspect
import json
import platform
import sqlite3
import subprocess
import sys
import time
from collections import Counter
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fitness_agent.agent import ollama_review
from fitness_agent.coach_review import review_plan
from quality_scenarios import SCENARIOS, scenario, case_facts, grade

PROTOCOL = 'coaching-quality-v1'


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def suite_signature():
    sources = ('quality_scenarios.py', 'evaluate_long_history.py', 'evaluate_phase1.py',
               'test_planning.py', 'test_tracker.py')
    return digest({'protocol': PROTOCOL, 'fixtures': {name: hashlib.sha256(
        (Path(__file__).parent / name).read_bytes()).hexdigest() for name in sources},
        'grading': inspect.getsource(grade)})


def database_digest(path):
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as db:
        return digest(list(db.iterdump()))


def evaluate(name, scratch, backend=None):
    started = time.monotonic()
    row = {'scenario': name, 'attempts': [], 'events': [], 'fixture_checks': {},
           'delivery_checks': {}, 'model_checks': {}, 'result': None}
    with scenario(name, scratch) as (db, payload, fixture_checks):
        row.update(fixture_checks=fixture_checks, facts=case_facts(payload), input_digest=digest(payload))
        before, original = database_digest(db), copy.deepcopy(payload)
        try:
            if not all(fixture_checks.values()):
                raise ValueError('Fixture does not meet its frozen expected facts.')
            if backend is None:
                row['outcome'] = 'fixtures_only'
                return row

            def recording(messages, tools, model):
                attempt = {'request': copy.deepcopy(messages)}
                row['attempts'].append(attempt)
                try:
                    attempt['response'] = backend(messages, tools, model)
                    return attempt['response']
                except Exception as exc:
                    attempt['error'] = f'{type(exc).__name__}: {exc}'
                    raise

            result = review_plan(payload, recording, structured=True,
                                 observer=lambda stage, attempt: row['events'].append({'stage': stage, 'attempt': attempt}))
            wire = json.loads(row['attempts'][-1]['response']['content'])
            delivery, model = grade(name, payload, result, wire)
            row.update(result=result, delivery_checks=delivery, model_checks=model,
                       outcome='passed' if all(delivery.values()) and all(model.values()) else 'quality_failure')
            first_verified = any(e['stage'] == 'review_verified' and e['attempt'] == 1 for e in row['events'])
            row['first_attempt_success'] = first_verified and row['outcome'] == 'passed'
            row['recovered_after_rejection'] = any(e['stage'] == 'review_rejected' for e in row['events'])
        except (ValueError, TypeError, KeyError) as exc:
            row.update(outcome='blocked' if row['attempts'] else 'fixture_error',
                       error=f'{type(exc).__name__}: {exc}')
        except Exception as exc:
            row.update(outcome='execution_error', error=f'{type(exc).__name__}: {exc}')
        finally:
            row['database_unchanged'] = database_digest(db) == before
            row['input_unchanged'] = payload == original
            if not row['database_unchanged'] or not row['input_unchanged']:
                row['outcome'] = 'integrity_failure'
            row['seconds'] = round(time.monotonic() - started, 3)
    return row


def summarize(rows):
    executed = [r for r in rows if r['attempts']]
    accepted_wire = [json.loads(r['attempts'][-1]['response']['content']) for r in rows if r['result']]
    return {'scenarios': len(rows), 'executions_with_model': len(executed),
            'model_calls_including_retries': sum(len(r['attempts']) for r in rows),
            'outcomes': dict(Counter(r['outcome'] for r in rows)),
            'first_attempt_success': sum(r.get('first_attempt_success', False) for r in rows),
            'recovered_after_rejection': sum(r.get('recovered_after_rejection', False) for r in rows),
            'accepted_delivery_passed': sum(bool(r['result']) and all(r['delivery_checks'].values()) for r in rows),
            'accepted_model_judgment_passed': sum(bool(r['result']) and all(r['model_checks'].values()) for r in rows),
            'scoped_refusals': sum(bool(r['result']) and any(v == 'insufficient_data' for v in r['result']['assessment'].values()) for r in rows),
            'accepted_model_scoped_refusals': sum(any(v == 'insufficient_data' for v in wire.get('assessment', {}).values()) for wire in accepted_wire),
            'integrity_failures': sum(not r['database_unchanged'] or not r['input_unchanged'] for r in rows)}


def compare(before, after):
    for key in ('protocol', 'suite_signature', 'mode'):
        if before.get(key) != after.get(key):
            raise ValueError(f'Incompatible reports: {key} changed.')
    if before['mode'] != 'run':
        raise ValueError('Fixture-only reports cannot compare model quality.')
    if not before.get('complete') or not after.get('complete'):
        raise ValueError('Incomplete runs cannot compare model quality.')
    def indexed(report):
        rows = {(r['scenario'], r['repetition']): r for r in report['results']}
        if len(rows) != len(report['results']):
            raise ValueError('Duplicate scenario/repetition in report.')
        return rows
    left, right = indexed(before), indexed(after)
    if not left or left.keys() != right.keys():
        raise ValueError('Scenario sets or repetition counts differ.')
    transitions = [{'scenario': key[0], 'repetition': key[1], 'before': left[key]['outcome'],
                    'after': right[key]['outcome']} for key in sorted(left)]
    return {'protocol': PROTOCOL, 'before': before['summary'], 'after': after['summary'],
            'before_model': before.get('model'), 'after_model': after.get('model'),
            'before_source': before.get('source'), 'after_source': after.get('source'),
            'transitions': transitions,
            'limit': 'Descriptive matched-case comparison, not statistical proof or model promotion.'}


def markdown(report):
    summary = report['summary']
    lines = ['# Agent quality report', '', f"Mode: {report['mode']}. Protocol: {PROTOCOL}. Complete: {report.get('complete', False)}.",
             '', 'Only synthetic histories and disposable databases were used.',
             'This evaluates conservative program policy, not clinical correctness or ideal training dose.',
             'Displayed facts are generated by Python. A safe block is not a correct model answer.', '',
             f"Executions with model: {summary['executions_with_model']}. Model calls including retries: {summary['model_calls_including_retries']}.",
             f"Outcomes: {json.dumps(summary['outcomes'], sort_keys=True)}.",
             f"First-attempt successes: {summary['first_attempt_success']}. Recovered after rejection: {summary['recovered_after_rejection']}.",
             '', '| Scenario | Repeat | Outcome | Calls | Final decision | Failed criteria |',
             '| --- | --- | --- | --- | --- | --- |']
    for row in report['results']:
        failed = [key for group in ('fixture_checks', 'delivery_checks', 'model_checks') for key, ok in row[group].items() if not ok]
        if row.get('error'):
            failed.append(row['error'].replace('|', '/').replace('\n', ' '))
        lines.append(f"| {row['scenario']} | {row['repetition']} | {row['outcome']} | {len(row['attempts'])} | {(row['result'] or {}).get('decision', 'none')} | {'; '.join(failed) or 'none'} |")
    lines += ['', 'Input, raw responses, correction requests, validation events and facts are retained in report.json.',
              'Some scoped refusals are required automatically by Python; inspect model_checks for what the model itself recognized.',
              'Blocked and execution-error runs remain in the denominator. No active model or personal plan was changed.']
    return '\n'.join(lines) + '\n'


def source_metadata():
    commit = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, text=True)
    return {'git_commit': commit.stdout.strip() if commit.returncode == 0 else None,
            'runtime_digest': digest({p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                     for p in sorted((ROOT / 'fitness_agent').glob('*.py'))}),
            'python': platform.python_version()}


def model_metadata(name):
    with urlopen('http://127.0.0.1:11434/api/tags', timeout=5) as response:
        installed = json.load(response)['models']
    match = next((m for m in installed if m['name'] == name), None)
    if match is None:
        raise ValueError(f'Model not installed: {name}. No download or active-model change was made.')
    with urlopen('http://127.0.0.1:11434/api/version', timeout=5) as response:
        version = json.load(response)['version']
    return {'name': name, 'digest': match['digest'], 'ollama_version': version,
            'temperature': 0.1, 'num_ctx': 16384, 'num_predict': 5000}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('fixtures', 'run', 'compare'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--model', default='qwen3:4b')
    parser.add_argument('--repeat', type=int, default=1)
    parser.add_argument('--scenarios', nargs='+', choices=tuple(SCENARIOS), default=list(SCENARIOS))
    parser.add_argument('--before', type=Path)
    parser.add_argument('--after', type=Path)
    args = parser.parse_args(argv)
    if args.repeat < 1 or len(set(args.scenarios)) != len(args.scenarios):
        parser.error('Use a positive repeat count and distinct scenarios.')
    if args.output.exists() and (not args.output.is_dir() or any(args.output.iterdir())):
        parser.error('Output must be a new or empty directory. Existing reports are preserved.')
    args.output.mkdir(parents=True, exist_ok=True)
    if args.mode == 'compare':
        if not args.before or not args.after:
            parser.error('Comparison requires --before and --after report.json files.')
        result = compare(json.loads(args.before.read_text(encoding='utf8')), json.loads(args.after.read_text(encoding='utf8')))
        (args.output / 'comparison.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf8')
        lines = ['# Matched-case comparison', '', result['limit'], '',
                 '| Scenario | Repeat | Before | After |', '| --- | --- | --- | --- |']
        lines += [f"| {row['scenario']} | {row['repetition']} | {row['before']} | {row['after']} |" for row in result['transitions']]
        (args.output / 'COMPARISON.md').write_text('\n'.join(lines) + '\n', encoding='utf8')
        print(json.dumps(result, ensure_ascii=False))
        return 0
    report = {'protocol': PROTOCOL, 'suite_signature': suite_signature(), 'mode': args.mode,
              'source': source_metadata(), 'created_at': datetime.now(timezone.utc).isoformat(),
              'model': model_metadata(args.model) if args.mode == 'run' else None,
              'planned_scenarios': args.scenarios, 'repetitions': args.repeat,
              'complete': False, 'results': []}
    backend = (lambda messages, tools, _default: ollama_review(messages, tools, args.model)) if args.mode == 'run' else None
    for repetition in range(1, args.repeat + 1):
        for name in args.scenarios:
            row = evaluate(name, args.output, backend)
            row['repetition'] = repetition
            report['results'].append(row)
            report['summary'] = summarize(report['results'])
            report['complete'] = len(report['results']) == len(args.scenarios) * args.repeat
            report['temporary_databases_removed'] = not any(args.output.glob('training-*'))
            (args.output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
            (args.output / 'REPORT.md').write_text(markdown(report), encoding='utf8')
            print(f"{repetition}/{name}: {row['outcome']} ({len(row['attempts'])} calls, {row['seconds']} s)", flush=True)
    allowed = {'fixtures_only'} if args.mode == 'fixtures' else {'passed'}
    return 0 if all(r['outcome'] in allowed for r in report['results']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
