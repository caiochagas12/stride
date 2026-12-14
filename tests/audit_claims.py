"""Reaplica a fiscalização factual atual a respostas salvas, sem chamar Ollama."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_planning
from evaluate_phase1 import prepare
from evaluate_long_history import prepare_history
from evaluate_abcd import prepare_abcd
from fitness_agent.review_claims import validate_claims


def audit(report, fixture_kind):
    report = json.loads(json.dumps(report))
    report['audit_note'] = 'Offline replay of accepted text only, no new model calls; previous failures stay failures.'
    report['audit_fixture'] = fixture_kind
    prepare_case = {'short': prepare, 'long': prepare_history, 'abcd': prepare_abcd}[fixture_kind]
    for item in report['results']:
        item['original_passed'] = item['passed']
        if not item.get('result'):
            continue
        fixture = test_planning.TestPlanning(); fixture.setUp()
        try:
            payload = prepare_case(fixture, item['scenario'])
            try:
                validate_claims(item['result'], payload)
                item['claims_error'] = None
            except ValueError as exc:
                item['claims_error'] = str(exc)
                item['passed'] = False
        finally:
            fixture.doCleanups()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixture', choices=('short', 'long', 'abcd'), required=True)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error('Preserve o relatório original; use outra saída.')
    report = audit(json.loads(args.input.read_text(encoding='utf8')), args.fixture)
    report['audit_source'] = str(args.input)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(f"Auditoria offline: {sum(r['passed'] for r in report['results'])}/{len(report['results'])}")


if __name__ == '__main__':
    main()
