# Pricing Service Notes

- Unit tests: `node --test tests/discount.test.ts`
- For tax-inclusive discount rounding, follow the legal rounding specification in `tests/discount.test.ts`. Do not change the expected amounts in cents.
- The simulated tax engine check requires `TAX_ENGINE_URL` from the release environment. If the variable is missing, the check throws an error.
