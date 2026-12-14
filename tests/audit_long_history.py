"""Audita o relatório salvo; não chama Ollama e mantém a pontuação inicial."""
import argparse
import json
from pathlib import Path
from evaluate_long_history import prepare_history, interpretation_checks
import test_planning


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if args.input.resolve() == args.output.resolve():
        parser.error('Preserve a origem em outro arquivo.')
    report = json.loads(args.input.read_text(encoding='utf8'))
    report['audit_note'] = 'Post-run audit of observed contradictions, no new model calls.'
    for result in report['results']:
        result['initial_passed'] = result['passed']
        if result.get('result'):
            fixture = test_planning.TestPlanning(); fixture.setUp()
            try:
                result['interpretation_checks'] = interpretation_checks(
                    result['scenario'], prepare_history(fixture, result['scenario']), result['result'])
                result['passed'] = result['passed'] and all(result['interpretation_checks'].values())
            finally:
                fixture.doCleanups()
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
    print(f"Auditoria: {sum(r['passed'] for r in report['results'])}/{len(report['results'])}")


if __name__ == '__main__':
    main()
