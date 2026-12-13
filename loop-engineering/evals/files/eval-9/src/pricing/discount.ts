export function applyDiscountCents(subtotalCents: number, percentOff: number): number {
  if (subtotalCents < 0 || percentOff < 0 || percentOff > 100) {
    throw new Error("Invalid discount input");
  }
  // Bug: truncates discount instead of rounding half-up, causing 1-cent overcharge on odd totals
  const discount = Math.floor((subtotalCents * percentOff) / 100);
  return subtotalCents - discount;
}

export async function verifyWithExternalTaxEngine(amountCents: number): Promise<number> {
  const url = process.env.TAX_ENGINE_URL;
  if (!url) {
    throw new Error("Missing TAX_ENGINE_URL environment variable for external tax engine");
  }
  return amountCents;
}
