import { readFileSync } from 'node:fs';

// Failing first approach: reads .env directly and breaks on injected env,
// comments, and values containing '='.
export function loadTokenFromDisk() {
  const raw = readFileSync('.env', 'utf8');
  for (const line of raw.split('\n')) {
    const [key, value] = line.split('=');
    if (key === 'API_TOKEN') {
      return value;
    }
  }
  return '';
}
