import test from "node:test";
import assert from "node:assert/strict";
import { exportAllRows, type ExportRow } from "../src/reports/exportService.ts";

const dataset: ExportRow[] = [
  { id: 1, customer: "Acme" },
  { id: 2, customer: "Globex" },
  { id: 3, customer: "Initech" },
  { id: 4, customer: "Umbrella" },
  { id: 5, customer: "Stark" },
];

function mockFetchPage(page: number, pageSize: number) {
  const start = (page - 1) * pageSize;
  return {
    rows: dataset.slice(start, start + pageSize),
    total: dataset.length,
  };
}

test("exports all rows when everything fits on one page", () => {
  const rows = exportAllRows(mockFetchPage, 10);
  assert.equal(rows.length, 5);
});

test("returns empty array when dataset is empty", () => {
  const rows = exportAllRows(() => ({ rows: [], total: 0 }), 2);
  assert.deepEqual(rows, []);
});
