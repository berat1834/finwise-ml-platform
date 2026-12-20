export type CurrencyCode = "TRY" | "USD";

/**
 * Purchasing power, not the exchange rate: what one dollar buys in the US costs this many lira
 * in Türkiye (World Bank, 2025). Same value as backend/app/services/currency.py.
 */
export const TL_PER_MODEL_DOLLAR = 17.74;

export const CURRENCIES: Record<CurrencyCode, { symbol: string; label: string; maxIncome: number; minLoan: number; maxLoan: number }> = {
  TRY: { symbol: "TL", label: "Türk lirası (TL)", maxIncome: 17_000_000, minLoan: 10_000, maxLoan: 8_000_000 },
  USD: { symbol: "$", label: "Dolar ($)", maxIncome: 1_000_000, minLoan: 500, maxLoan: 500_000 },
};

export function asCurrency(code: unknown): CurrencyCode {
  return code === "TRY" ? "TRY" : "USD";
}

export function formatMoney(value: number, currency: CurrencyCode): string {
  return `${Math.round(value).toLocaleString("tr-TR")} ${CURRENCIES[currency].symbol}`;
}

/** Converts a typed amount; anything that is not a number is left as it is. */
export function convertText(text: string, to: CurrencyCode): string {
  const value = Number(text);
  if (text.trim() === "" || !Number.isFinite(value)) return text;
  return String(Math.round(to === "TRY" ? value * TL_PER_MODEL_DOLLAR : value / TL_PER_MODEL_DOLLAR));
}
