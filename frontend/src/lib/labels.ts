/** User-facing names of the model inputs. Never show the raw column names in the UI. */
export const FEATURE_LABELS: Record<string, string> = {
  person_age: "Yaş",
  person_income: "Yıllık gelir",
  person_emp_length: "Çalışma süresi",
  person_home_ownership: "Ev durumu",
  loan_amnt: "Kredi tutarı",
  loan_int_rate: "Faiz oranı",
  loan_percent_income: "Kredinin gelire oranı",
  loan_intent: "Kredi amacı",
  loan_grade: "Kredi notu",
  cb_person_cred_hist_length: "Kredi geçmişi",
  cb_person_default_on_file: "Ödenmemiş borç kaydı",
};

export const HOME_OPTIONS = [
  { value: "RENT", label: "Kirada oturuyorum" },
  { value: "OWN", label: "Ev benim, borcu yok" },
  { value: "MORTGAGE", label: "Ev benim, kredisi sürüyor" },
  { value: "OTHER", label: "Diğer" },
];

export const INTENT_OPTIONS = [
  { value: "PERSONAL", label: "Kişisel ihtiyaç" },
  { value: "EDUCATION", label: "Eğitim" },
  { value: "MEDICAL", label: "Sağlık" },
  { value: "VENTURE", label: "İş kurma" },
  { value: "HOMEIMPROVEMENT", label: "Ev yenileme" },
  { value: "DEBTCONSOLIDATION", label: "Borç kapatma" },
];

const VALUE_LABELS: Record<string, string> = {
  ...Object.fromEntries([...HOME_OPTIONS, ...INTENT_OPTIONS].map((o) => [o.value, o.label])),
  RENT: "Kiracı",
  OWN: "Ev sahibi",
  MORTGAGE: "Ev kredisi sürüyor",
  Y: "Var",
  N: "Yok",
};

export function featureLabel(name: string): string {
  // Encoded names look like "num__person_income"
  const plain = name.split("__").pop() ?? name;
  return FEATURE_LABELS[plain] ?? Object.entries(FEATURE_LABELS).find(([key]) => plain.startsWith(`${key}_`))?.[1] ?? plain;
}

export function valueLabel(value: string): string {
  return VALUE_LABELS[value] ?? value;
}

/** A predicted risk is never certain, so 0% and 100% are not shown. */
export function formatRisk(risk: number): string {
  const percent = Math.round(risk * 100);
  if (percent < 1) return "%1'den az";
  return percent > 99 ? "%99'dan fazla" : `%${percent}`;
}

export function formatPercent(ratio: number): string {
  return `%${Math.round(ratio * 100)}`;
}
