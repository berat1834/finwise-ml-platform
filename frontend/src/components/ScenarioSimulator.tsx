import React, { useCallback, useEffect, useState } from "react";
import { Loader2, Wand2 } from "lucide-react";
import { getImprovementOptions } from "@/lib/api";
import { asCurrency, formatMoney } from "@/lib/currency";
import { formatRisk } from "@/lib/labels";
import { ApplicationFormData, ApprovalPath, ImprovementOptionsResponse } from "@/types";

const rowClass = "p-3 rounded-xl bg-slate-50 dark:bg-dark-900 text-sm text-slate-700 dark:text-slate-200";

function pathText(path: ApprovalPath, formData: ApplicationFormData) {
  const currency = asCurrency(formData.currency);
  const loan = <>istediğiniz tutar <strong>{formatMoney(path.loan_amnt ?? 0, currency)}</strong> olursa</>;
  const income = <>yıllık geliriniz <strong>{formatMoney(path.person_income ?? 0, currency)}</strong> olursa</>;
  switch (path.code) {
    case "lower_loan": return <>Yalnızca {loan}</>;
    case "higher_income": return <>Tutar aynı kalır, {income}</>;
    case "both": return <>Hem {loan} hem de {income}</>;
    default: return <>Geçmişte ödenmemiş borç kaydınız olmasaydı (hemen değiştirilemez)</>;
  }
}

/** For a refusal: the smallest changes that would be approved. Otherwise: a few what-if trials. */
export default function ScenarioSimulator({ formData, approved }: { formData: ApplicationFormData; approved: boolean }) {
  const [data, setData] = useState<ImprovementOptionsResponse | null>(null);
  const [loading, setLoading] = useState(!approved);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      setData(await getImprovementOptions(formData));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Hesaplanamadı. Lütfen tekrar deneyin.");
    } finally {
      setLoading(false);
    }
  }, [formData]);

  useEffect(() => {
    if (approved) return;
    const timer = setTimeout(load, 0);
    return () => clearTimeout(timer);
  }, [approved, load]);

  const paths = data?.approval_paths ?? [];
  const scenarios = data?.suggestions?.filter((s) => s.approval_probability_delta > 0) ?? [];

  return (
    <section aria-label={approved ? "Ne değişirse sonuç değişir?" : "Onay almak için ne yapabilirsiniz?"} className="bg-white dark:bg-dark-800 p-5 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm print:hidden">
      <h3 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
        <Wand2 className="text-brand-500" size={18} /> {approved ? "Ne değişirse sonuç değişir?" : "Onay almak için ne yapabilirsiniz?"}
      </h3>

      {approved && !data && (
        <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 mb-4">Daha düşük tutar veya daha yüksek gelirle riskin nasıl değiştiğini deneyin.</p>
      )}
      {error && <p className="text-sm text-red-600 dark:text-red-400 my-3" role="alert">{error}</p>}
      {!data && (approved || error) && (
        <button onClick={load} disabled={loading} className="px-4 py-2 bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white rounded-xl font-semibold text-sm transition flex items-center gap-2">
          {loading && <Loader2 className="animate-spin" size={16} />} Dene
        </button>
      )}
      {!approved && loading && <p className="mt-3 text-sm text-slate-600 dark:text-slate-300 flex items-center gap-2"><Loader2 className="animate-spin" size={16} /> Hesaplanıyor...</p>}

      {data && !approved && (
        <>
          {paths.length > 0 ? (
            <>
              <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">{paths.length > 1 ? "Şunlardan yalnızca biri bu sistemde uygun bulunmanız için yeterli:" : "Şu değişiklik bu sistemde uygun bulunmanız için yeterli:"}</p>
              <ul className="mt-3 space-y-2">
                {paths.map((path) => (
                  <li key={path.code} className={rowClass}>
                    {pathText(path, formData)}: <span className="font-semibold text-emerald-700 dark:text-emerald-400">risk {formatRisk(path.risk)} olur, başvuru uygun bulunur</span>.
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p className="text-sm text-slate-600 dark:text-slate-300 mt-2">Tutarı %90&apos;a kadar azaltmak veya geliri iki katına çıkarmak bile bu başvuruda yeterli olmuyor. Önce varsa gecikmiş borçları kapatıp birkaç ay sonra yeniden denemek daha doğru olur.</p>
          )}
          <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">Yalnızca belgeleyebileceğiniz geliri yazın. Bu hesap modelin tahminidir, bankanın onayını garanti etmez.</p>
        </>
      )}

      {data && approved && scenarios.length === 0 && (
        <p className="text-sm text-slate-600 dark:text-slate-300 mt-2">Tutarı %25&apos;e kadar azaltmak veya geliri %15 artırmak bu başvuruda riski düşürmüyor.</p>
      )}
      {data && approved && scenarios.length > 0 && (
        <ul className="mt-3 space-y-2">
          {scenarios.map((s) => (
            <li key={s.code} className={rowClass}><span className="font-semibold">{s.title}:</span> risk {formatRisk(1 - s.simulated.onay_olasiligi)} olur.</li>
          ))}
        </ul>
      )}
    </section>
  );
}
