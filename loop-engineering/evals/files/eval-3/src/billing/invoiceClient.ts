export interface Invoice {
  id: string;
  amountCents: number;
  currency: string;
}

export async function fetchInvoice(
  invoiceId: string,
  loader: (id: string) => Promise<Invoice>,
  maxRetries = 3,
): Promise<Invoice> {
  let tmpCnt = 0;
  let lastError: unknown;

  while (tmpCnt < maxRetries) {
    try {
      return await loader(invoiceId);
    } catch (error) {
      lastError = error;
      tmpCnt += 1;
    }
  }

  throw lastError instanceof Error
    ? lastError
    : new Error(`Failed to fetch invoice ${invoiceId} after ${tmpCnt} attempts`);
}
