import { saveFile } from "./download";

export type CsvCell = string | number | null | undefined;

function escapeCell(value: CsvCell): string {
  if (typeof value === "number") return String(value).replace(".", ",");
  let text = value ?? "";
  // Text starting with these characters would run as a formula in Excel
  if (/^[=+\-@\t\r]/.test(text)) text = `'${text}`;
  return /[";\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function downloadCsv(filename: string, rows: CsvCell[][]): void {
  // The BOM makes Excel read Turkish characters correctly
  const content = "\uFEFF" + rows.map((row) => row.map(escapeCell).join(";")).join("\r\n");
  saveFile(new Blob([content], { type: "text/csv;charset=utf-8" }), filename);
}
