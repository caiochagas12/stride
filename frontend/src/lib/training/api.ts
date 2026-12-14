import type { TrainingState, TrainingCommand } from './types';
import { parseTrainingState } from './state-contract';

export const errorMessage = (error: unknown): string =>
  error instanceof Error ? error.message : 'Unexpected error. Please try again.';

export class ApiError extends Error {
  constructor(message: string, public readonly retryable: boolean, public readonly status?: number) {
    super(message);
    this.name = 'ApiError';
  }
}
const temporaryStatus = (status: number) => status === 408 || status === 429 || status >= 500;
async function request(path: string, init?: RequestInit): Promise<unknown> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), path === '/api/ask' ? 240000 : 15000);
  try {
    const response = await fetch(path, { ...init, signal: controller.signal });
    let result: unknown;
    try { result = await response.json(); }
    catch { throw new ApiError('The server returned an unreadable response.', response.ok || temporaryStatus(response.status), response.status); }
    if (!response.ok) {
      const message = typeof result === 'object' && result !== null && 'error' in result && typeof result.error === 'string'
        ? result.error : 'Could not complete the operation.';
      throw new ApiError(message, temporaryStatus(response.status), response.status);
    }
    return result;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    throw new ApiError('Could not reach Fitness Agent.', true);
  } finally { clearTimeout(timeout); }
}
export async function apiRequest<T>(path: string, body?: unknown): Promise<T> {
  let headers: Record<string, string> = {};
  if (body !== undefined) {
    const token = await request('/api/token');
    if (typeof token !== 'object' || token === null || !('token' in token) || typeof token.token !== 'string') {
      throw new ApiError('The server returned an invalid session token.', false);
    }
    headers = { 'Content-Type': 'application/json', 'X-Log-Token': token.token };
  }
  return await request(path, {
    method: body === undefined ? 'GET' : 'POST', headers,
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  }) as T;
}

export interface TrainingRepository {
  load(): Promise<TrainingState>;
  execute(command: TrainingCommand): Promise<TrainingState>;
}

export const trainingRepository: TrainingRepository = {
  load: async () => parseTrainingState(await apiRequest<unknown>('/api/state')),
  execute: async (command) => parseTrainingState(await apiRequest<unknown>('/api/state', command)),
};
