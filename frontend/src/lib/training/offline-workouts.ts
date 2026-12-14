import { TRACKER_LIMITS as LIMITS } from '../../generated/tracker-contract';
import type { TrainingCommand, TrainingState } from './types';
import { validateTraining } from './validation';
import { parseTrainingState } from './state-contract';
import { ApiError, errorMessage } from './api';

const PREFIX = 'stride-outbox-v1:';
const CACHE = 'stride-training-cache-v1';
type QueueStorage = Pick<Storage, 'getItem' | 'setItem' | 'removeItem' | 'key' | 'length'>;
export type PendingCommand = { action: 'addSession'; session: Extract<TrainingCommand, { session: unknown }>['session'] & { id: string } };
export interface PendingWorkout {
  command: PendingCommand;
  status: 'waiting' | 'attention';
  attempts: number;
  nextAttemptAt: number;
  error: string;
}
function record(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
function pendingCommand(value: unknown): PendingCommand {
  if (!record(value) || value.action !== 'addSession' || !record(value.session)
      || typeof value.session.id !== 'string' || !value.session.id.trim() || value.session.id.length > LIMITS.sessionId) {
    throw Error('Invalid pending workout. The saved item has not been removed.');
  }
  return { action: 'addSession', session: { ...validateTraining({ action: 'addSession', session: value.session }), id: value.session.id } };
}
export function readPendingWorkouts(storage: QueueStorage): PendingWorkout[] {
  const result: PendingWorkout[] = [];
  for (let index = 0; index < storage.length; index++) {
    const key = storage.key(index);
    if (!key?.startsWith(PREFIX)) continue;
    const raw = storage.getItem(key);
    if (raw === null) continue;
    const item: unknown = JSON.parse(raw);
    if (!record(item) || (item.status !== 'waiting' && item.status !== 'attention')
        || !Number.isSafeInteger(item.attempts) || typeof item.attempts !== 'number' || item.attempts < 0
        || typeof item.nextAttemptAt !== 'number' || !Number.isFinite(item.nextAttemptAt) || typeof item.error !== 'string') {
      throw Error('A pending workout could not be read. Its saved data has been preserved.');
    }
    const command = pendingCommand(item.command);
    if (key !== PREFIX + command.session.id) throw Error('Pending workout identifier mismatch. Saved data preserved.');
    result.push({ command, status: item.status, attempts: item.attempts, nextAttemptAt: item.nextAttemptAt, error: item.error });
  }
  return result;
}
export function queueWorkout(storage: QueueStorage, value: PendingCommand): void {
  const command = pendingCommand(value);
  const key = PREFIX + command.session.id;
  const pending = readPendingWorkouts(storage);
  const duplicate = pending.some(item => item.command.session.id !== command.session.id
    && item.command.session.date === command.session.date
    && ((command.session.routineId !== '' && item.command.session.routineId === command.session.routineId)
      || item.command.session.routine.trim().toLocaleLowerCase() === command.session.routine.trim().toLocaleLowerCase()));
  if (duplicate) throw Error('This workout is already waiting to sync for this date. Your current draft has been kept.');
  const previous = storage.getItem(key);
  if (previous !== null) {
    const existing = pending.find(item => item.command.session.id === command.session.id);
    if (!existing || JSON.stringify(existing.command) !== JSON.stringify(command)) throw Error('This workout is already waiting to sync with different values.');
    return;
  }
  storage.setItem(key, JSON.stringify({ command, status: 'waiting', attempts: 0, nextAttemptAt: 0, error: '' }));
}
export function retryPendingWorkout(storage: QueueStorage, id: string): void {
  const item = readPendingWorkouts(storage).find(entry => entry.command.session.id === id);
  if (item) storage.setItem(PREFIX + id, JSON.stringify({ ...item, status: 'waiting', nextAttemptAt: 0, error: '' }));
}
export async function syncPendingWorkouts(storage: QueueStorage, execute: (command: PendingCommand) => Promise<TrainingState>,
  onSaved: (state: TrainingState, id: string) => void, now = Date.now()): Promise<void> {
  for (const item of readPendingWorkouts(storage)) {
    if (item.status !== 'waiting' || item.nextAttemptAt > now) continue;
    try {
      let state: TrainingState;
      try { state = parseTrainingState(await execute(item.command)); }
      catch (error) {
        if (error instanceof ApiError) throw error;
        throw new ApiError('Could not verify the server acknowledgement. The workout remains on this device.', true);
      }
      if (!state.sessions.some(session => session.id === item.command.session.id)) {
        throw new ApiError('The server did not confirm this workout. It remains on this device.', true);
      }
      storage.removeItem(PREFIX + item.command.session.id);
      onSaved(state, item.command.session.id);
    } catch (error) {
      const retryable = error instanceof ApiError && error.retryable;
      const attempts = item.attempts + 1;
      storage.setItem(PREFIX + item.command.session.id, JSON.stringify({ ...item, attempts,
        status: retryable ? 'waiting' : 'attention', error: errorMessage(error),
        nextAttemptAt: now + Math.min(60000, 5000 * 2 ** Math.min(attempts - 1, 4)) }));
    }
  }
}
export function saveTrainingCache(storage: Pick<Storage, 'setItem'>, state: TrainingState): void {
  parseTrainingState(state);
  storage.setItem(CACHE, JSON.stringify(state));
}
export function readTrainingCache(storage: Pick<Storage, 'getItem'>): TrainingState | null {
  const raw = storage.getItem(CACHE);
  return raw === null ? null : parseTrainingState(JSON.parse(raw));
}
