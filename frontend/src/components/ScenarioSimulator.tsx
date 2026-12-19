import React, { useState } from "react";
import { Loader2, Wand2 } from "lucide-react";
import { getImprovementOptions } from "@/lib/api";
import { formatPercent } from "@/lib/labels";
import { ApplicationFormData, ImprovementSuggestion } from "@/types";

export default function ScenarioSimulator({ formData }: { formData: ApplicationFormData }) {
  const [scenarios, setScenarios] = useState<ImprovementSuggestion[] | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const tryScenarios = async () => {
    setLoading(true);
    setError("");
    try {
      const res = await getImprovementOptions(formData);
      setScenarios(res.suggestions.filter((s) => s.approval_probability_delta > 0));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Hesaplanamadı. Lütfen tekrar deneyin.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section id="simulator-section" className="bg-white dark:bg-dark-800 p-5 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm print:hidden">
      <h3 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
        <Wand2 className="text-brand-500" size={18} /> Ne değişirse sonuç değişir?
      </h3>

      {scenarios === null && (
        <>
          <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 mb-4">Daha düşük tutar veya daha yüksek gelirle riskin nasıl değiştiğini deneyin.</p>
          <button onClick={tryScenarios} disabled={loading} className="px-4 py-2 bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white rounded-xl font-semibold text-sm transition flex items-center gap-2">
            {loading && <Loader2 className="animate-spin" size={16} />} Dene
          </button>
        </>
      )}
      {error && <p className="text-sm text-red-600 dark:text-red-400 mt-3" role="alert">{error}</p>}

      {scenarios?.length === 0 && (
        <p className="text-sm text-slate-600 dark:text-slate-300 mt-2">Tutarı %25&apos;e kadar azaltmak veya geliri %15 artırmak bu başvuruda riski düşürmüyor.</p>
      )}
      {scenarios && scenarios.length > 0 && (
        <ul className="mt-3 space-y-2">
          {scenarios.map((s) => (
            <li key={s.code} className="p-3 rounded-xl bg-slate-50 dark:bg-dark-900 text-sm text-slate-700 dark:text-slate-200">
              <span className="font-semibold">{s.title}:</span> risk {formatPercent(1 - s.simulated.onay_olasiligi)} olur,{" "}
              <span className={s.simulated.tahmin === "ONAYLANDI" ? "font-semibold text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400"}>
                {s.simulated.tahmin === "ONAYLANDI" ? "başvuru uygun bulunur" : "başvuru yine uygun bulunmaz"}
              </span>.
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
