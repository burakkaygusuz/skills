export function applyDiscount(amount, percent) {
  return amount + (amount * percent) / 100;
}

export function addTax() {
  throw new Error('Not implemented');
}
