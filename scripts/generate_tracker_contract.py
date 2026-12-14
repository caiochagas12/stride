"""Generate TypeScript from the tracker Pydantic schemas; --check detects drift."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pydantic import TypeAdapter
from fitness_agent.tracker_contract import CommandInput, LIMITS, TrainingState

OUTPUT = ROOT / 'frontend/src/generated/tracker-contract.ts'


def check_supported(schema):
    allowed = {'$ref', '$defs', 'type', 'anyOf', 'oneOf', 'const', 'enum', 'properties',
               'required', 'items', 'minimum', 'maximum', 'exclusiveMinimum',
               'exclusiveMaximum', 'format', 'title', 'default', 'discriminator'}
    unsupported = set(schema) - allowed
    if unsupported:
        raise ValueError(f'Runtime parser needs support for: {sorted(unsupported)}')
    if 'format' in schema and schema['format'] != 'date':
        raise ValueError('Runtime parser only supports the date format.')
    for key in ('$defs', 'properties'):
        for child in schema.get(key, {}).values():
            check_supported(child)
    for key in ('anyOf', 'oneOf'):
        for child in schema.get(key, []):
            check_supported(child)
    if 'items' in schema:
        check_supported(schema['items'])


def ts_type(schema):
    if '$ref' in schema:
        return schema['$ref'].rsplit('/', 1)[1]
    if 'const' in schema:
        return json.dumps(schema['const'])
    if 'enum' in schema:
        return ' | '.join(json.dumps(value) for value in schema['enum'])
    for keyword in ('anyOf', 'oneOf'):
        if keyword in schema:
            return ' | '.join(ts_type(value) for value in schema[keyword])
    kind = schema.get('type')
    if kind == 'object':
        required = schema.get('required', [])
        return '{\n' + ''.join(f'  {key}{"" if key in required else "?"}: {ts_type(value)};\n'
                              for key, value in schema.get('properties', {}).items()) + '}'
    if kind == 'array':
        return f'Array<{ts_type(schema["items"])}>'
    if kind in ('integer', 'number'):
        return 'number'
    if kind in ('string', 'boolean', 'null'):
        return kind
    raise ValueError(f'Unsupported tracker schema: {schema}')


def generate():
    command = TypeAdapter(CommandInput).json_schema()
    state = TrainingState.model_json_schema()
    check_supported(command)
    check_supported(state)
    definitions = command.get('$defs', {}) | state.get('$defs', {})
    return ('export const TRACKER_LIMITS = ' + json.dumps(LIMITS, indent=2) + ' as const;\n\n'
            + '\n\n'.join(f'export type {name} = {ts_type(schema)};' for name, schema in sorted(definitions.items()))
            + f'\n\nexport type TrainingState = {ts_type(state)};\n'
            + f'export type TrainingCommand = {ts_type(command)};\n'
            + '\nexport const TRAINING_STATE_SCHEMA = ' + json.dumps(state, separators=(',', ':')) + ';\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    expected = generate()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding='utf8') != expected:
            parser.exit(1, 'Tracker contract is outdated. Run scripts/generate_tracker_contract.py.\n')
        print('Tracker contract matches Python schemas.')
    else:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT.write_text(expected, encoding='utf8')
        print(OUTPUT)


if __name__ == '__main__':
    main()
