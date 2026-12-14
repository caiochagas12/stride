"""Reavalia justificativas arquivadas sem chamar o modelo nem sobrescrever a origem."""
import argparse
import json
from pathlib import Path
from evaluate_phase1 import prepare
from test_planning import TestPlanning
from review_facts import factual_checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error('A origem deve ser preservada; escolha outro arquivo de saída.')
    report = json.loads(args.input.read_text(encoding='utf8'))
    report['audit_source'] = str(args.input)
    report['rubric'] = 'decision-and-known-factual-patterns-v2'
    report['audit_note'] = 'Offline audit of archived responses, not a new model execution.'
    for item in report['results']:
        item['original_passed'] = item['passed']
        if item.get('result'):
            fixture = TestPlanning(); fixture.setUp()
            try:
                item['factual_checks'] = factual_checks(prepare(fixture, item['scenario']), item['result'])
                item['passed'] = item['passed'] and all(item['factual_checks'].values())
            finally:
                fixture.doCleanups()
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(f"{report['model']}: {sum(r['passed'] for r in report['results'])}/{len(report['results'])}")


if __name__ == '__main__':
    main()
