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
  const url = URL.createObjectURL(new Blob([content], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
