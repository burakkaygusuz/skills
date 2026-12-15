export function countWords(text) {
  const counts = new Map();
  for (const word of text.toLowerCase().match(/[a-z']+/g) ?? []) {
    counts.set(word, (counts.get(word) ?? 0) + 1);
  }
  return counts;
}

export function topWords(text, n) {
  return [...countWords(text)].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, n);
}
