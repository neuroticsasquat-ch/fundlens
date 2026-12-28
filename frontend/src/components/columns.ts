import type { Column } from "./DataTable";

/**
 * `columns` without those whose figure no row has. For a state's tables: a kind of money it does
 * not have, or has not loaded, is null on every row, and is left out rather than shown as a column
 * of dashes (state foundation spec §3.4).
 */
export function columnsWithFigures<T>(columns: Column<T>[], rows: T[]): Column<T>[] {
  return columns.filter(
    ({ sortValue }) => sortValue === undefined || rows.some((row) => sortValue(row) !== null),
  );
}
