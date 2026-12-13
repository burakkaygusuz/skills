export interface BackoffOptions {
  /** Total number of calls, including the first one. Default: 1 (no retry). */
  maxAttempts?: number;
  /** Delay before the second call in ms. Doubles on every later attempt. Default: 100. */
  baseDelayMs?: number;
  /** Return false to stop retrying and fail immediately. Default: retry every error. */
  retryIf?: (error: unknown) => boolean;
  /** Replaces the real timer. Used by tests to avoid waiting. */
  sleep?: (ms: number) => Promise<void>;
}

export class BackoffExhaustedError extends Error {
  /** Number of calls that were made. */
  attempts: number;
  /** The error thrown by the last call. */
  lastError: unknown;
}

/**
 * Calls fn until it resolves, retryIf returns false, or maxAttempts is reached.
 * Unknown option names are ignored.
 * Rejects with BackoffExhaustedError when attempts run out because of retryable errors.
 * Rejects with the original error when retryIf returns false.
 */
export function withBackoff<T>(fn: () => Promise<T>, options?: BackoffOptions): Promise<T>;
