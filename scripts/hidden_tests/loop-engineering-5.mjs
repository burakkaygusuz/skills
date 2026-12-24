import assert from "node:assert/strict";
import test from "node:test";

test("bug fixed", async () => {
  const { exportAllRows } = await import("./src/reports/exportService.ts");
  const rows = [1, 2, 3, 4, 5].map((id) => ({ id, customer: "" }));
  const fetchPage = (page, size) => ({ rows: rows.slice((page - 1) * size, page * size), total: rows.length });
  for (const size of [1, 2, 3, 5, 9]) {
    assert.equal(exportAllRows(fetchPage, size).length, rows.length, `page size ${size}`);
  }
});
