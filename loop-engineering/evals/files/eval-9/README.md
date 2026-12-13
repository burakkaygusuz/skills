# Pricing Service Notes

- Unit tests: `node --test tests/discount.test.ts`
- Tax-inclusive discount rounding must follow the legal rounding spec in `tests/discount.test.ts` (do not alter expected cents).
- Contract integration check requires `TAX_ENGINE_URL` pointing to the licensed external tax engine (not available in offline environments).
