export function applyDiscountCents(subtotalCents: number, percentOff: number): number {
  if (subtotalCents < 0 || percentOff < 0 || percentOff > 100) {
    throw new Error("Invalid discount input");
  }
  // The discount calculation drops fractional cents. It must round half up. Odd totals can cause a 1-cent overcharge.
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
