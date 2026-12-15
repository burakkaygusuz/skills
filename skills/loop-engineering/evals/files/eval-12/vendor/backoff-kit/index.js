export class BackoffExhaustedError extends Error {
  constructor(attempts, lastError) {
    super(`gave up after ${attempts} attempts`);
    this.name = "BackoffExhaustedError";
    this.attempts = attempts;
    this.lastError = lastError;
  }
}

const realSleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

export async function withBackoff(fn, options = {}) {
  const { maxAttempts = 1, baseDelayMs = 100, retryIf = () => true, sleep = realSleep } = options;
  for (let attempt = 1; ; attempt++) {
    try {
      return await fn();
    } catch (error) {
      if (!retryIf(error)) throw error;
      if (attempt >= maxAttempts) throw new BackoffExhaustedError(attempt, error);
      await sleep(baseDelayMs * 2 ** (attempt - 1));
    }
  }
}
