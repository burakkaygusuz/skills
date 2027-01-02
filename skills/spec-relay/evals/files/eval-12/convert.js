export function toCelsius(fahrenheit) {
  return Math.round(((fahrenheit - 32) * 5) / 9);
}

export function toFahrenheit(celsius) {
  return Math.round((celsius * 9) / 5 + 30);
}
