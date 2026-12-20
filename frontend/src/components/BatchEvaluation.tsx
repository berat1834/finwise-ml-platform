"use client";

import React, { useState } from "react";
import { AlertCircle, Download, FileSpreadsheet, Loader2, Upload } from "lucide-react";
import { evaluateBatch } from "@/lib/api";
import { formatPercent, formatRisk } from "@/lib/labels";
import { BatchResult } from "@/types";

const COLUMNS = "person_age, person_income, person_emp_length, person_home_ownership, loan_amnt, loan_intent, cb_person_default_on_file, cb_person_cred_hist_length";
const SHOWN = 100;
const MAX_FILE_SIZE = 900_000;
const buttonClass = "flex items-center gap-2 px-4 py-2 rounded-xl font-semibold text-sm transition";
const number = (value: number) => Math.round(value).toLocaleString("tr-TR");
const outcomeText = (defaulted: boolean | null) => (defaulted === null ? "" : defaulted ? "Ödemedi" : "Ödedi");

function downloadCsv(result: BatchResult) {
  const lines = result.items.map((i) => [i.line, i.age, i.income, i.amount, `${Math.round(i.risk * 100)}`, i.approved ? "Uygun" : "Uygun değil", outcomeText(i.defaulted)].join(";"));
  const text = ["Satır;Yaş;Yıllık gelir ($);Kredi ($);Risk (%);Sonuç;Gerçekte", ...lines].join("\r\n");
  // The mark makes Excel read Turkish letters correctly
  const url = URL.createObjectURL(new Blob(["\ufeff", text], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "toplu_degerlendirme.csv";
  link.click();
  URL.revokeObjectURL(url);
}

export default function BatchEvaluation() {
  const [result, setResult] = useState<BatchResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const run = async (source: () => Promise<{ csv: string } | { sample: true }>) => {
    setBusy(true);
    setError("");
    setResult(null);
    try {
      setResult(await evaluateBatch(await source()));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Dosya değerlendirilemedi.");
    } finally {
      setBusy(false);
    }
  };

  const handleFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = ""; // the same file can be chosen again after a correction
    if (!file) return;
    run(async () => {
      if (file.size > MAX_FILE_SIZE) throw new Error("Dosya çok büyük. En fazla 2.000 başvuru yükleyin.");
      return { csv: await file.text() };
    });
  };

  const hasOutcome = result?.accuracy !== null && result?.accuracy !== undefined;
  const headClass = "py-2 pr-4 font-medium whitespace-nowrap";

  return (
    <section className="bg-white dark:bg-dark-800 p-5 sm:p-6 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm" aria-label="Toplu değerlendirme">
      <h2 className="text-lg font-bold text-slate-800 dark:text-white">Toplu değerlendirme</h2>
      <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 mb-4">Bir dosyadaki tüm başvuruları tek seferde değerlendirir ve en riskliden başlayarak sıralar. Sonuçlar kaydedilmez.</p>

      <div className="flex flex-wrap gap-3">
        <button type="button" disabled={busy} onClick={() => run(async () => ({ sample: true }))} className={`${buttonClass} bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white`}>
          <FileSpreadsheet size={16} /> 500 örnek kayıtla dene
        </button>
        <label className={`${buttonClass} border border-slate-300 dark:border-dark-600 text-slate-700 dark:text-slate-200 focus-within:ring-2 focus-within:ring-brand-500 ${busy ? "opacity-60" : "cursor-pointer hover:bg-slate-50 dark:hover:bg-dark-700"}`}>
          <Upload size={16} /> CSV dosyası seç
          <input type="file" accept=".csv,text/csv" disabled={busy} onChange={handleFile} className="sr-only" />
        </label>
        {busy && <Loader2 className="animate-spin text-brand-600 self-center" size={22} aria-label="Değerlendiriliyor" />}
      </div>
      <details className="mt-3 text-sm text-slate-600 dark:text-slate-300">
        <summary className="cursor-pointer">Dosya nasıl olmalı?</summary>
        <p className="mt-2">En fazla 2.000 satır ve şu sütun adları: <code className="break-words text-xs">{COLUMNS}</code>. Gerçek sonuç biliniyorsa <code className="text-xs">loan_status</code> sütunu da eklenebilir (1: ödemedi, 0: ödedi). Tutarlar dolar olmalıdır.</p>
      </details>

      {error && <p role="alert" className="mt-4 p-3 rounded-xl bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 text-sm flex items-center gap-2"><AlertCircle size={18} className="shrink-0" /> {error}</p>}

      {result && (
        <div className="mt-6 space-y-6 text-sm text-slate-700 dark:text-slate-200">
          <dl className="grid grid-cols-2 lg:grid-cols-4 gap-3">
            {[
              ["Değerlendirilen", number(result.evaluated)],
              ["Uygun bulunan", `${number(result.approved)} (${formatPercent(result.approved / result.evaluated)})`],
              ["Ortalama risk", formatPercent(result.average_risk)],
              hasOutcome ? ["Doğru tahmin", formatPercent(result.accuracy as number)] : ["Uygun bulunan tutar", `${number(result.approved_amount)} $`],
            ].map(([label, value]) => (
              <div key={label} className="p-3 rounded-xl bg-slate-50 dark:bg-dark-900">
                <dd className="text-xl font-bold text-slate-900 dark:text-white">{value}</dd>
                <dt className="text-slate-600 dark:text-slate-300">{label}</dt>
              </div>
            ))}
          </dl>

          {result.skipped > 0 && (
            <div className="p-3 rounded-xl bg-amber-50 dark:bg-amber-900/20 text-amber-900 dark:text-amber-100">
              <p className="font-semibold">{number(result.skipped)} satır atlandı.</p>
              <ul className="mt-1">{result.errors.map((e) => <li key={e.line}>Satır {e.line}: {e.error}</li>)}</ul>
            </div>
          )}

          <div className="max-w-2xl">
            <h3 className="font-semibold text-slate-800 dark:text-white mb-2">Risk dağılımı</h3>
            <dl className="space-y-2">
              {result.bands.map((b) => (
                <div key={b.band} className="grid grid-cols-[5rem_1fr_auto] items-center gap-3">
                  <dt>{b.band}</dt>
                  <div className="h-4" aria-hidden="true"><div className="h-full rounded-r bg-blue-600" style={{ width: `${(b.count / Math.max(...result.bands.map((x) => x.count))) * 100}%` }} /></div>
                  <dd className="tabular-nums text-right">{number(b.count)} kişi{b.actual !== null && `, ${formatPercent(b.actual)} ödemedi`}</dd>
                </div>
              ))}
            </dl>
          </div>

          <div>
            <div className="flex flex-wrap justify-between items-center gap-2 mb-2">
              <h3 className="font-semibold text-slate-800 dark:text-white">En riskli başvurular</h3>
              <button type="button" onClick={() => downloadCsv(result)} className="flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-dark-600 font-semibold hover:bg-slate-50 dark:hover:bg-dark-700"><Download size={15} /> Tüm listeyi indir</button>
            </div>
            <div className="overflow-auto max-h-[420px]">
              <table className="w-full text-left">
                <thead className="border-b border-slate-200 dark:border-dark-700 text-slate-500 dark:text-slate-400">
                  <tr>{["Satır", "Yaş", "Yıllık gelir", "Kredi", "Risk", "Sonuç", ...(hasOutcome ? ["Gerçekte"] : [])].map((h) => <th key={h} scope="col" className={headClass}>{h}</th>)}</tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-dark-700 tabular-nums">
                  {result.items.slice(0, SHOWN).map((i) => (
                    <tr key={i.line}>
                      <td className="py-2 pr-4">{i.line}</td>
                      <td className="py-2 pr-4">{i.age}</td>
                      <td className="py-2 pr-4 whitespace-nowrap">{number(i.income)} $</td>
                      <td className="py-2 pr-4 whitespace-nowrap">{number(i.amount)} $</td>
                      <td className="py-2 pr-4 font-semibold">{formatRisk(i.risk)}</td>
                      <td className="py-2 pr-4 whitespace-nowrap">{i.approved ? "✓ Uygun" : "✕ Uygun değil"}</td>
                      {hasOutcome && <td className="py-2 pr-4">{outcomeText(i.defaulted)}</td>}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {result.items.length > SHOWN && <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">İlk {SHOWN} satır gösteriliyor. Tamamı indirilen dosyada.</p>}
          </div>
        </div>
      )}
    </section>
  );
}
