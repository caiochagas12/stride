"""Mede respostas HTTP locais de uma instância descartável identificada."""
import argparse
import json
import math
import statistics
import time
from urllib.request import urlopen
import control

ENDPOINTS = {'/api/health': None, '/api/state': 'sessions', '/api/history': 'sessions',
             '/api/analyses': 'analyses', '/api/proposals': 'proposals', '/api/weekly-reviews': None}

def valid_payload(endpoint, payload):
    if endpoint == '/api/health':
        return payload == {'service': 'fitness-agent', 'storage': 'sqlite', 'api': 'fastapi'}
    if endpoint == '/api/weekly-reviews':
        return isinstance(payload, list)
    key = ENDPOINTS[endpoint]
    if not isinstance(payload, dict) or not isinstance(payload.get(key), list):
        return False
    return endpoint != '/api/state' or isinstance(payload.get('routines'), list)

def summarize(samples, max_ms=None):
    values = [s['elapsed_ms'] for s in samples if s['ok']]
    return {'count': len(samples), 'errors': sum(not s['ok'] for s in samples),
            'median_ms': statistics.median(values) if values else None,
            'min_ms': min(values) if values else None, 'max_ms': max(values) if values else None,
            'over_budget': sum(s['elapsed_ms'] > max_ms for s in samples) if max_ms is not None else None}

def measure(path, count=5, max_ms=None):
    if not 1 <= count <= 50 or (max_ms is not None and (not math.isfinite(max_ms) or max_ms <= 0)):
        raise ValueError('Use 1 a 50 amostras e um limite positivo finito em ms.')
    doctor = control.doctor(path)
    instance = control.manifest(path)
    samples = {endpoint: [] for endpoint in ENDPOINTS}
    for _ in range(count):
        for endpoint in ENDPOINTS:
            sample = {'ok': False}
            start = time.perf_counter()
            try:
                with urlopen(instance['url'] + endpoint, timeout=10) as response:
                    payload = json.load(response)
                    sample['status'] = response.status
                    sample['ok'] = (response.status == 200
                        and response.headers.get('X-Verification-Instance') == instance['identity']
                        and valid_payload(endpoint, payload))
                    if not sample['ok']:
                        sample['error'] = 'HTTP, identidade ou formato da resposta divergente.'
            except Exception as exc:
                sample['error'] = type(exc).__name__
            sample['elapsed_ms'] = round((time.perf_counter() - start) * 1000, 3)
            samples[endpoint].append(sample)
    summary = {endpoint: summarize(values, max_ms) for endpoint, values in samples.items()}
    result = {'scope': 'Local HTTP GET including full body and JSON parsing. No browser, WAN, load test or Ollama.',
              'cache': 'App already started; OS caches uncontrolled. No speedup claim.',
              'fixture': {'sessions': doctor['sessions'], 'routines': doctor['routines']},
              'max_ms': max_ms, 'samples': samples, 'summary': summary,
              'passed': all(not s['errors'] and not s['over_budget'] for s in summary.values())}
    control.write_json(path / 'evidence/http-timing.json', result)
    if not result['passed']:
        raise RuntimeError('Falha HTTP, formato ou limite. Consulte evidence/http-timing.json.')
    return result

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--samples', type=int, default=5)
    parser.add_argument('--max-ms', type=float)
    args = parser.parse_args()
    result = measure(control.run_dir(args.run), args.samples, args.max_ms)
    print(json.dumps({'passed': result['passed'], 'summary': result['summary']}, ensure_ascii=False))
