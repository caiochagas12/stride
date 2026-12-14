"""Evaluate retrieval only, without a model, network, or personal records."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fitness_agent.scientific_library import REFERENCES, RETRIEVAL_VERSION, reference_snapshot, search_references


def evaluate(cases):
    results = []
    for case in cases:
        packet = search_references(case['query'], case['domains'], limit=3)
        ids = [item['reference_id'] for item in packet['matches']]
        relevant = not ids if case['expect_empty'] else bool(set(ids) & set(case['expected_any']))
        results.append({
            'id': case['id'], 'passed': relevant and len(ids) <= 3,
            'returned': ids, 'expected_any': case['expected_any'],
            'expect_empty': case['expect_empty'],
            'response_bytes_utf8': len(json.dumps(packet, ensure_ascii=False).encode('utf-8')),
        })
    snapshot = reference_snapshot(REFERENCES)
    return {
        'scope': 'retrieval only; no LLM or clinical validation',
        'library_version': snapshot['version'],
        'retrieval_version': RETRIEVAL_VERSION,
        'library_fingerprint': snapshot['fingerprint'],
        'cases': len(results), 'passed': sum(item['passed'] for item in results),
        'results': results,
    }


if __name__ == '__main__':
    cases = json.loads(Path(__file__).with_name('fixtures').joinpath('rag_cases.json').read_text(encoding='utf-8'))
    report = evaluate(cases)
    print(json.dumps(report, ensure_ascii=True, indent=2))
    raise SystemExit(0 if report['passed'] == report['cases'] else 1)
