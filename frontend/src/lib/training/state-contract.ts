import { TRAINING_STATE_SCHEMA } from '../../generated/tracker-contract';
import type { TrainingState } from '../../generated/tracker-contract';

interface Schema {
  $ref?: string;
  type?: string;
  anyOf?: Schema[];
  oneOf?: Schema[];
  const?: unknown;
  enum?: unknown[];
  properties?: Record<string, Schema>;
  required?: string[];
  items?: Schema;
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
  exclusiveMaximum?: number;
  format?: string;
}
const definitions: Record<string, Schema> = TRAINING_STATE_SCHEMA.$defs;
const record = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

function matches(value: unknown, schema: Schema): boolean {
  if (schema.$ref) {
    const target = definitions[schema.$ref.split('/').at(-1) ?? ''];
    return target !== undefined && matches(value, target);
  }
  if (schema.anyOf) return schema.anyOf.some(option => matches(value, option));
  if (schema.oneOf) return schema.oneOf.filter(option => matches(value, option)).length === 1;
  if ('const' in schema && value !== schema.const) return false;
  if (schema.enum && !schema.enum.includes(value)) return false;
  switch (schema.type) {
    case 'object':
      return record(value) && (schema.required ?? []).every(key => key in value)
        && Object.entries(schema.properties ?? {}).every(([key, field]) => !(key in value) || matches(value[key], field));
    case 'array': return Array.isArray(value) && schema.items !== undefined && value.every(item => matches(item, schema.items!));
    case 'string':
      return typeof value === 'string' && (schema.format !== 'date'
        || (/^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0, 10) === value));
    case 'integer':
    case 'number':
      return typeof value === 'number' && Number.isFinite(value)
        && (schema.type !== 'integer' || Number.isSafeInteger(value))
        && (schema.minimum === undefined || value >= schema.minimum)
        && (schema.maximum === undefined || value <= schema.maximum)
        && (schema.exclusiveMinimum === undefined || value > schema.exclusiveMinimum)
        && (schema.exclusiveMaximum === undefined || value < schema.exclusiveMaximum);
    case 'null': return value === null;
    case 'boolean': return typeof value === 'boolean';
    default: return false;
  }
}

export function parseTrainingState(value: unknown): TrainingState {
  if (!matches(value, TRAINING_STATE_SCHEMA)) throw Error('Saved workout data does not match the server contract. Your local data has been kept.');

  return value as TrainingState;
}
