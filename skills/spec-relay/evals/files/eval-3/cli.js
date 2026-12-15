import { readFileSync } from 'node:fs';
import { countWords } from './wordcount.js';

const [command, file] = process.argv.slice(2);
if (command === 'count') {
  for (const [word, count] of countWords(readFileSync(file, 'utf8'))) {
    console.log(`${word} ${count}`);
  }
}
