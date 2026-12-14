import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseMeasurementResult } from '../src/lib/training/body-measurement';

test('measurement acknowledgement distinguishes saved from pending approval', () => {
  assert.deepEqual(parseMeasurementResult({ status: 'saved' }), { status: 'saved' });
  const pending = { status: 'confirmation_required', current: 80, token: 'revision', suspect: false, changed: false };
  assert.deepEqual(parseMeasurementResult(pending), pending);
  assert.equal(parseMeasurementResult({ ...pending, current: null, token: null, suspect: true }).status, 'confirmation_required');
});

test('malformed confirmations cannot authorize or pretend to save a measurement', () => {
  for (const value of [null, {}, { status: 'unknown' }, { status: 'confirmation_required', current: '80' },
    { status: 'confirmation_required', current: Infinity, token: 'x', suspect: false, changed: false }]) {
    assert.throws(() => parseMeasurementResult(value));
  }
});
