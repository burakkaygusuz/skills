export function bumpPatch(semver) {
  const [major, minor, patch] = semver.split('.').map(Number);
  return `${major}.${minor}.${patch + 2}`;
}
