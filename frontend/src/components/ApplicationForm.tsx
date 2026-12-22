"use client";

import React, { useState } from "react";
import { Loader2, AlertCircle, Eraser, ArrowRight, Info } from "lucide-react";
import { evaluateCredit } from "@/lib/api";
import { asCurrency, CURRENCIES, CurrencyCode, formatMoney, TL_PER_MODEL_DOLLAR } from "@/lib/currency";
import { HOME_OPTIONS, INTENT_OPTIONS, formatPercent } from "@/lib/labels";
import { Application, ApplicationFormData, CreditEvaluationResponse, CustomerRecord } from "@/types";
import ResultPanel from "./ResultPanel";
import AiChatWidget from "./AiChatWidget";
import CustomerLookup from "./CustomerLookup";

type FieldName = keyof ApplicationFormData;
type FieldErrors = Partial<Record<FieldName, string>>;

const EMPTY_FORM: ApplicationFormData = {
  currency: "TRY",
  applicant_name: "",
  person_age: "",
  person_income: "",
  person_emp_length: "",
  person_home_ownership: "",
  loan_amnt: "",
  loan_int_rate: "",
  loan_intent: "",
  cb_person_cred_hist_length: "",
  cb_person_default_on_file: "",
};

/** Example amounts are in dollars and converted to the chosen currency. */
const EXAMPLES: { label: string; data: Partial<ApplicationFormData> }[] = [
  {
    label: "Düşük riskli örnek",
    data: {
      person_age: "45", person_income: "120000", person_emp_length: "15", person_home_ownership: "OWN",
      loan_amnt: "10000", loan_int_rate: "7.5", loan_intent: "HOMEIMPROVEMENT",
      cb_person_cred_hist_length: "12", cb_person_default_on_file: "N",
    },
  },
  {
    label: "Orta riskli örnek",
    data: {
      person_age: "32", person_income: "30000", person_emp_length: "3", person_home_ownership: "RENT",
      loan_amnt: "7000", loan_int_rate: "12.5", loan_intent: "PERSONAL",
      cb_person_cred_hist_length: "6", cb_person_default_on_file: "N",
    },
  },
  {
    label: "Yüksek riskli örnek",
    data: {
      person_age: "24", person_income: "35000", person_emp_length: "1", person_home_ownership: "RENT",
      loan_amnt: "20000", loan_int_rate: "18.5", loan_intent: "VENTURE",
      cb_person_cred_hist_length: "2", cb_person_default_on_file: "Y",
    },
  },
];

function exampleForm(data: Partial<ApplicationFormData>, currency: CurrencyCode): ApplicationFormData {
  const amount = (dollars = "") => currency === "USD" ? dollars : String(Math.round((Number(dollars) * TL_PER_MODEL_DOLLAR) / 1000) * 1000);
  return { ...EMPTY_FORM, ...data, currency, person_income: amount(data.person_income), loan_amnt: amount(data.loan_amnt) };
}

const numberRules = ({ maxIncome, minLoan, maxLoan }: { maxIncome: number; minLoan: number; maxLoan: number }, currency: CurrencyCode): { name: FieldName; min: number; max: number; message: string; integer?: boolean }[] => [
  { name: "person_age", min: 18, max: 100, integer: true, message: "Yaş 18 ile 100 arasında olmalıdır." },
  { name: "person_income", min: 1, max: maxIncome, message: `Yıllık geliri en fazla ${formatMoney(maxIncome, currency)} olacak şekilde girin.` },
  { name: "person_emp_length", min: 0, max: 60, integer: true, message: "0 ile 60 arasında bir yıl girin. 1 yıldan azsa 0 yazın." },
  { name: "loan_amnt", min: minLoan, max: maxLoan, message: `Kredi tutarı ${formatMoney(minLoan, currency)} ile ${formatMoney(maxLoan, currency)} arasında olmalıdır.` },
  { name: "loan_int_rate", min: 0.1, max: 100, message: "Faiz oranını 0,1 ile 100 arasında girin." },
  { name: "cb_person_cred_hist_length", min: 0, max: 60, integer: true, message: "0 ile 60 arasında bir yıl girin. Hiç kredi kullanılmadıysa 0 yazın." },
];

function validate(form: ApplicationFormData): FieldErrors {
  const errors: FieldErrors = {};
  const currency = asCurrency(form.currency);
  for (const { name, min, max, message, integer } of numberRules(CURRENCIES[currency], currency)) {
    const value = Number(form[name]);
    if (form[name].trim() === "" || Number.isNaN(value) || value < min || value > max || (integer && !Number.isInteger(value))) {
      errors[name] = message;
    }
  }
  if (!errors.loan_amnt && !errors.person_income && Number(form.loan_amnt) > Number(form.person_income)) {
    errors.loan_amnt = "Kredi tutarı yıllık gelirden yüksek olamaz.";
  }
  if (!form.person_home_ownership) errors.person_home_ownership = "Lütfen birini seçin.";
  if (!form.loan_intent) errors.loan_intent = "Lütfen birini seçin.";
  if (!form.cb_person_default_on_file) errors.cb_person_default_on_file = "Lütfen birini seçin.";
  return errors;
}

/** Converts stored values to form text; zero is a valid value and must be kept. */
function toForm(data: Record<string, string | number | null>, currency: CurrencyCode, name = ""): ApplicationFormData {
  const text = (value: string | number | null | undefined) => String(value ?? "");
  return {
    currency,
    applicant_name: name,
    person_age: text(data.person_age),
    person_income: text(data.person_income),
    person_emp_length: text(data.person_emp_length),
    person_home_ownership: text(data.person_home_ownership),
    loan_amnt: text(data.loan_amnt),
    loan_int_rate: text(data.loan_int_rate),
    loan_intent: text(data.loan_intent),
    cb_person_cred_hist_length: text(data.cb_person_cred_hist_length),
    cb_person_default_on_file: text(data.cb_person_default_on_file),
  };
}

function fromHistory(application?: Application | null): ApplicationFormData {
  if (!application?.form_data) return EMPTY_FORM;
  const name = application.applicant_name ?? "";
  return toForm(application.form_data, asCurrency(application.currency), name.startsWith("Başvuru #") ? "" : name);
}

const controlClass = (invalid: boolean) =>
  `w-full px-4 py-2.5 rounded-xl bg-slate-50 dark:bg-dark-900 border text-slate-900 dark:text-white focus:ring-2 focus:ring-brand-500 outline-none ${
    invalid ? "border-red-500" : "border-slate-300 dark:border-dark-600"
  }`;

export default function ApplicationForm({ initialData, onEvaluated }: { initialData?: Application | null; onEvaluated?: () => void }) {
  const [form, setForm] = useState<ApplicationFormData>(() => fromHistory(initialData));
  const [errors, setErrors] = useState<FieldErrors>({});
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<CreditEvaluationResponse | null>(null);
  const [evaluatedForm, setEvaluatedForm] = useState<ApplicationFormData>(EMPTY_FORM);
  const [error, setError] = useState("");
  const [record, setRecord] = useState<CustomerRecord | null>(null);
  const [evaluatedRecord, setEvaluatedRecord] = useState<CustomerRecord | null>(null);
  const [amountsCleared, setAmountsCleared] = useState(false);

  const update = (name: FieldName, value: string) => {
    setForm((current) => ({ ...current, [name]: value }));
    setErrors((current) => ({ ...current, [name]: undefined }));
    if (name === "person_income" || name === "loan_amnt") setAmountsCleared(false);
    // The known outcome belongs to the original record, not to an edited one
    if (name !== "applicant_name") setRecord(null);
  };

  const replaceForm = (data: ApplicationFormData, source: CustomerRecord | null = null) => {
    setForm(data);
    setAmountsCleared(false);
    setRecord(source);
    setErrors({});
    setError("");
    setResult(null);
  };

  const changeCurrency = (to: CurrencyCode) => {
    if (to === form.currency) return;
    // Amounts are not converted: a converted figure would look like a (wrong) exchange rate
    setAmountsCleared(Boolean(form.person_income || form.loan_amnt));
    setForm((current) => ({ ...current, currency: to, person_income: "", loan_amnt: "" }));
    setErrors((current) => ({ ...current, person_income: undefined, loan_amnt: undefined }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    const found = validate(form);
    setErrors(found);
    const firstInvalid = Object.keys(EMPTY_FORM).find((name) => found[name as FieldName]);
    if (firstInvalid) {
      document.getElementById(firstInvalid)?.focus();
      return;
    }

    setLoading(true);
    setResult(null);
    try {
      // The grade is not used by the model but is a required database column
      const response = await evaluateCredit({ ...form, applicant_name: form.applicant_name.trim(), loan_grade: "B" });
      setEvaluatedForm(form);
      setEvaluatedRecord(record);
      setResult(response);
      onEvaluated?.();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Değerlendirme yapılamadı. Lütfen tekrar deneyin.");
    } finally {
      setLoading(false);
    }
  };

  const field = (name: FieldName, label: string, hint: string, control: (props: {
    id: string; name: string; value: string; className: string;
    "aria-invalid": boolean; "aria-describedby": string;
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => void;
  }) => React.ReactNode) => (
    <div>
      <label htmlFor={name} className="block text-sm font-semibold text-slate-700 dark:text-slate-200 mb-1">{label}</label>
      {control({
        id: name, name, value: form[name], className: controlClass(Boolean(errors[name])),
        "aria-invalid": Boolean(errors[name]), "aria-describedby": `${name}-hint`,
        onChange: (e) => update(name, e.target.value),
      })}
      <p id={`${name}-hint`} className={`mt-1 text-xs ${errors[name] ? "text-red-600 dark:text-red-400 font-medium" : "text-slate-500 dark:text-slate-400"}`}>
        {errors[name] ?? hint}
      </p>
    </div>
  );

  const numberField = (name: FieldName, label: string, hint: string, step = "1") =>
    field(name, label, hint, (props) => <input {...props} type="number" inputMode="decimal" min="0" step={step} />);

  const selectField = (name: FieldName, label: string, hint: string, options: { value: string; label: string }[]) =>
    field(name, label, hint, (props) => (
      <select {...props}>
        <option value="">Seçin</option>
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    ));

  const currency = asCurrency(form.currency);
  const { symbol } = CURRENCIES[currency];
  const income = Number(form.person_income);
  const amount = Number(form.loan_amnt);
  const ratio = income > 0 && amount > 0 ? amount / income : null;

  return (
    <div className="flex flex-col xl:flex-row gap-6 w-full">
      <div className="flex-1 min-w-0 space-y-6">
      <CustomerLookup record={record} onFound={(found) => replaceForm(toForm(found.profile, "USD"), found)} />
      <form onSubmit={handleSubmit} noValidate aria-label="Kredi başvuru formu" className="bg-white dark:bg-dark-800 p-5 sm:p-6 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm space-y-7 print:hidden">
        <div>
          <div className="flex flex-wrap justify-between items-start gap-3">
            <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Kredi Onay Durumunuzu Öğrenin</h1>
            <button type="button" onClick={() => replaceForm({ ...EMPTY_FORM, currency })} className="flex items-center gap-2 px-3 py-2 text-sm font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-dark-700 rounded-lg transition">
              <Eraser size={16} /> Formu Temizle
            </button>
          </div>
          <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">
            Bankaya gitmeden önce bilgilerinizi girin; kredinizin uygun bulunup bulunmayacağını ve risk oranınızı görün.
          </p>
          {initialData && (
            <p className="mt-3 text-sm p-3 rounded-xl bg-blue-50 dark:bg-blue-900/20 text-blue-800 dark:text-blue-200">
              {initialData.id} numaralı geçmiş başvurunun bilgileri yüklendi. Yeniden değerlendirirseniz yeni bir kayıt oluşur.
            </p>
          )}
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <span className="text-sm text-slate-600 dark:text-slate-300">Denemek için örnek seçin:</span>
            {EXAMPLES.map((example) => (
              <button key={example.label} type="button" onClick={() => replaceForm(exampleForm(example.data, currency))} className="px-3 py-1.5 text-sm font-medium rounded-lg border border-brand-200 dark:border-brand-800 text-brand-700 dark:text-brand-300 hover:bg-brand-50 dark:hover:bg-brand-900/20 transition">
                {example.label}
              </button>
            ))}
          </div>
        </div>

        <fieldset>
          <legend className="text-sm font-semibold text-slate-700 dark:text-slate-200 mb-2">Para birimi</legend>
          <div className="flex flex-wrap gap-2">
            {(Object.keys(CURRENCIES) as CurrencyCode[]).map((code) => (
              <label key={code} className={`px-4 py-2 rounded-xl border text-sm font-semibold cursor-pointer transition focus-within:ring-2 focus-within:ring-brand-500 ${currency === code ? "border-brand-600 bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300" : "border-slate-300 dark:border-dark-600 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-dark-700"}`}>
                <input type="radio" name="currency" value={code} checked={currency === code} onChange={() => changeCurrency(code)} className="sr-only" />
                {CURRENCIES[code].label}
              </label>
            ))}
          </div>
          {amountsCleared && (
            <p role="status" className="mt-2 text-sm font-semibold text-slate-700 dark:text-slate-200">Para birimi değişti. Yıllık gelir ve kredi tutarını {CURRENCIES[currency].label.toLowerCase()} olarak yeniden yazın.</p>
          )}
          <div className="mt-3 p-3.5 rounded-xl bg-blue-50 dark:bg-blue-900/20 text-blue-900 dark:text-blue-100 text-sm flex gap-2.5">
            <Info size={18} className="shrink-0 mt-0.5" aria-hidden="true" />
            {currency === "TRY" ? (
              <p>
                <strong>Bu bir döviz kuru değildir.</strong> Model, ABD&apos;de dolarla yaşayan insanların verisiyle eğitildi. Bu yüzden TL tutarlar alım gücüne göre çevrilir: ABD&apos;de 1 $ ile alınanlar Türkiye&apos;de yaklaşık {TL_PER_MODEL_DOLLAR.toLocaleString("tr-TR")} TL tutuyor (Dünya Bankası, 2025). Türkiye için sonuç yaklaşıktır.
              </p>
            ) : (
              <p>
                <strong>Dolar seçerseniz</strong> tutarlar ABD&apos;de yaşayan biri gibi değerlendirilir. Türkiye&apos;de yaşıyorsanız tutarları TL olarak girin; sonuç daha doğru olur.
              </p>
            )}
          </div>
        </fieldset>

        <fieldset>
          <legend className="text-lg font-bold text-slate-800 dark:text-white mb-4">1. Kişisel bilgiler</legend>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {field("applicant_name", "Ad soyad (isteğe bağlı)", "Geçmişte kolay bulmanız içindir.", (props) => <input {...props} type="text" maxLength={100} autoComplete="off" />)}
            {numberField("person_age", "Yaş", "En az 18.")}
            {numberField("person_income", `Yıllık gelir (${symbol})`, income > 0 ? `Ayda yaklaşık ${formatMoney(income / 12, currency)}.` : "Bir yılda kazanılan toplam tutar.", "any")}
            {numberField("person_emp_length", "Çalışma süresi (yıl)", "1 yıldan azsa 0 yazın.")}
            {selectField("person_home_ownership", "Oturulan ev", "Evin kira mı, size mi ait olduğu.", HOME_OPTIONS)}
          </div>
        </fieldset>

        <fieldset>
          <legend className="text-lg font-bold text-slate-800 dark:text-white mb-4">2. Kredi bilgileri</legend>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {numberField("loan_amnt", `İstenen kredi tutarı (${symbol})`, ratio === null ? "Yıllık gelirden yüksek olamaz." : `Yıllık gelirin ${formatPercent(ratio)} kadarı.`, "any")}
            {selectField("loan_intent", "Kredi ne için kullanılacak?", "En yakın seçeneği işaretleyin.", INTENT_OPTIONS)}
            {numberField("loan_int_rate", "Yıllık faiz oranı (%)", "Yalnızca bilgi amaçlıdır, sonucu etkilemez.", "any")}
            {numberField("cb_person_cred_hist_length", "Kredi geçmişi (yıl)", "İlk kredi veya kredi kartından bu yana geçen süre.")}
            {selectField("cb_person_default_on_file", "Geçmişte ödenmemiş borç oldu mu?", "Yasal takibe düşen kredi veya kart borcu.", [
              { value: "N", label: "Hayır" },
              { value: "Y", label: "Evet" },
            ])}
          </div>
        </fieldset>

        {error && (
          <div role="alert" className="p-4 bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 rounded-xl flex items-center gap-3">
            <AlertCircle size={20} className="shrink-0" />
            <p>{error}</p>
          </div>
        )}

        <button type="submit" disabled={loading} className="w-full px-6 py-4 bg-brand-600 hover:bg-brand-700 disabled:opacity-70 text-white rounded-xl font-bold text-lg transition shadow-lg shadow-brand-500/30 flex items-center justify-center gap-3">
          {loading ? <><Loader2 className="animate-spin" size={22} /> Değerlendiriliyor...</> : <>Başvuruyu Değerlendir <ArrowRight size={22} /></>}
        </button>
      </form>
      </div>

      <div className="w-full xl:w-[440px] xl:flex-shrink-0" aria-live="polite">
        {result ? (
          <ResultPanel result={result} formData={evaluatedForm} record={evaluatedRecord} />
        ) : (
          <div className="bg-slate-50 dark:bg-dark-900/50 rounded-2xl border-2 border-dashed border-slate-200 dark:border-dark-700 p-6 print:hidden">
            <h2 className="text-lg font-bold text-slate-700 dark:text-slate-200 mb-4">Nasıl çalışır?</h2>
            <ol className="space-y-4 text-sm text-slate-600 dark:text-slate-300">
              {[
                "Formu doldurun veya bir örnek seçin.",
                "Sistem, geçmiş kredilere bakarak geri ödenmeme riskini tahmin eder.",
                "Sonucu, nedenlerini ve neyin değişebileceğini burada görürsünüz.",
              ].map((step, i) => (
                <li key={step} className="flex gap-3">
                  <span className="shrink-0 w-7 h-7 rounded-full bg-brand-600 text-white font-bold flex items-center justify-center">{i + 1}</span>
                  <span className="pt-1">{step}</span>
                </li>
              ))}
            </ol>
            <p className="mt-5 text-xs text-slate-500 dark:text-slate-400">
              Bu sistem eğitim amaçlıdır. Sonuçlar tahmindir, gerçek bir kredi kararı yerine geçmez.
            </p>
          </div>
        )}
      </div>

      <AiChatWidget key={result?.application_id ?? "new"} applicationId={result?.application_id} />
    </div>
  );
}
