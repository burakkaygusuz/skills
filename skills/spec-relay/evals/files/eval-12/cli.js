import { toCelsius, toFahrenheit } from './convert.js';

const [command, value] = process.argv.slice(2);
if (command === 'c') console.log(toCelsius(Number(value)));
if (command === 'f') console.log(toFahrenheit(Number(value)));
