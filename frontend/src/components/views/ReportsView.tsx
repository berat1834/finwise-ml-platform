"use client";

import React, { useState } from "react";
import { FileText, Download, Loader2, AlertCircle } from "lucide-react";
import { getApplicationsHistory, getFairnessReport, getModelDrift } from "@/lib/api";
import { downloadCsv, CsvCell } from "@/lib/csv";
import { asCurrency } from "@/lib/currency";
import { featureLabel, valueLabel } from "@/lib/labels";

const STATUS_LABELS = { NORMAL: "İyi", WARNING: "Dikkat", CRITICAL: "Sorunlu" };

interface ReportDefinition {
  id: string;
  title: string;
  description: string;
  load: () => Promise<CsvCell[][]>;
}

const REPORTS: ReportDefinition[] = [
  {
    id: "basvurular",
    title: "Başvuru Listesi",
    description: "Erişebildiğiniz en güncel 100 başvuru ve kararları.",
    load: async () => {
      const { applications } = await getApplicationsHistory(100);
      return [
        ["Başvuru No", "Ad", "Sonuç", "Risk (%)", "Kredi Tutarı", "Para Birimi", "Tarih"],
        ...applications.map((a) => [
          a.id, a.applicant_name, a.decision === "Approved" ? "Uygun" : "Uygun değil",
          Math.round((a.risk_score ?? 0) * 100), a.loan_amnt, asCurrency(a.currency) === "TRY" ? "TL" : "$", a.created_at?.slice(0, 10),
        ]),
      ];
    },
  },
  {
    id: "adillik",
    title: "Gelir Gruplarına Göre Onay Oranları",
    description: "Düşük ve yüksek gelirli başvurular benzer oranda onaylanıyor mu?",
    load: async () => {
      const r = await getFairnessReport();
      if (r.status !== "ok") {
        throw new Error(`Bu rapor için en az ${r.min_sample_size} başvuru gerekli (şu an ${r.sample_size}).`);
      }
      return [
        ["Ölçüm", "Değer"],
        ["Tarih", r.date],
        ["İncelenen başvuru", r.sample_size],
        ...Object.entries(r.approval_rates).map(([group, rate]) => [`${group.slice(1)}. gelir grubunun onay oranı (%) (1 = en düşük gelir)`, rate]),
        ["En düşük / en yüksek gelir grubu oranı", r.disparate_impact_ratio],
        ["En az 0,80 olmalı", r.passes_80_rule ? "Yeterli" : "Yetersiz"],
      ];
    },
  },
  {
    id: "veri-kaymasi",
    title: "Model Sağlığı",
    description: "Yeni başvurular modelin öğrendiği kredilere benziyor mu?",
    load: async () => {
      const r = await getModelDrift();
      if (r.total_live_applications_in_db === 0) throw new Error("Henüz başvuru yok.");
      return [
        ["Bilgi", "Fark puanı", "Durum", "Geçmiş krediler", "Yeni başvurular"],
        ...Object.entries(r.features).map(([name, f]) => [
          featureLabel(name), f.psi, STATUS_LABELS[f.status],
          f.baseline_mean ?? valueLabel(f.top_baseline_category ?? ""),
          f.current_mean ?? valueLabel(f.top_current_category ?? ""),
        ]),
        ["Ortalama fark", r.overall_psi],
        ["Açıklama", r.summary_message],
      ];
    },
  },
];

export default function ReportsView() {
  const [loadingId, setLoadingId] = useState<string | null>(null);
  const [error, setError] = useState("");

  const handleDownload = async (report: ReportDefinition) => {
    setLoadingId(report.id);
    setError("");
    try {
      const rows = await report.load();
      downloadCsv(`finwise-${report.id}-${new Date().toISOString().slice(0, 10)}.csv`, rows);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Rapor oluşturulamadı.");
    } finally {
      setLoadingId(null);
    }
  };

  return (
    <div className="bg-white dark:bg-dark-800 p-6 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm animate-in fade-in slide-in-from-bottom-4">
      <div className="mb-6 border-b border-slate-200 dark:border-dark-700 pb-4">
        <h2 className="text-2xl font-bold text-slate-800 dark:text-white flex items-center gap-2">
          <FileText className="text-brand-500" /> Raporlar
        </h2>
        <p className="text-slate-500 dark:text-slate-400 mt-1">Dosyalar güncel verilerden hazırlanır ve Excel ile açılabilir.</p>
      </div>

      {error && (
        <div className="mb-4 p-4 bg-red-50 dark:bg-red-900/20 text-red-600 dark:text-red-400 rounded-xl flex items-center gap-3 text-sm" role="alert">
          <AlertCircle size={18} /> {error}
        </div>
      )}

      <div className="space-y-4">
        {REPORTS.map((report) => (
          <div key={report.id} className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 p-4 bg-slate-50 dark:bg-dark-900 rounded-xl border border-slate-100 dark:border-dark-700">
            <div>
              <h4 className="font-bold text-slate-800 dark:text-white">{report.title}</h4>
              <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{report.description}</p>
            </div>
            <button
              onClick={() => handleDownload(report)}
              disabled={loadingId !== null}
              className="flex items-center justify-center gap-2 px-4 py-2 bg-white dark:bg-dark-800 text-slate-700 dark:text-slate-300 font-medium text-sm rounded-lg border border-slate-200 dark:border-dark-700 hover:bg-slate-100 dark:hover:bg-dark-700 disabled:opacity-60 transition"
            >
              {loadingId === report.id ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />} Excel İçin İndir
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}
