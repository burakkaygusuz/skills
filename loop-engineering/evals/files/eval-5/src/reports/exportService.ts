export interface ExportRow {
  id: number;
  customer: string;
}

export interface PageResult<T> {
  rows: T[];
  total: number;
}

export function exportAllRows(
  fetchPage: (page: number, pageSize: number) => PageResult<ExportRow>,
  pageSize: number,
): ExportRow[] {
  if (pageSize <= 0) {
    throw new Error("pageSize must be positive");
  }

  const firstPage = fetchPage(1, pageSize);
  const collected = [...firstPage.rows];
  const totalPages = Math.ceil(firstPage.total / pageSize);

  for (let page = 2; page < totalPages; page += 1) {
    const nextPage = fetchPage(page, pageSize);
    collected.push(...nextPage.rows);
  }

  return collected;
}
