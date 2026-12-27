import { loadTokenFromDisk } from './legacy-parser.js';

export function buildAuthHeader() {
  const token = loadTokenFromDisk();
  return { Authorization: `Bearer ${token}` };
}
