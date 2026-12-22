import React, { useState } from "react";
import { CheckCircle2, CircleHelp, XCircle, ShieldAlert, Download, Loader2, Printer, ThumbsUp, ThumbsDown } from "lucide-react";
import ShapChart from "./ShapChart";
import ScenarioSimulator from "./ScenarioSimulator";
import LoanCalculator from "./LoanCalculator";
import { downloadApplicationPdf } from "@/lib/api";
import { formatPercent, formatRisk } from "@/lib/labels";
import { ApplicationFormData, CreditEvaluationResponse, CustomerRecord, PaymentBurden } from "@/types";

const cardClass = "bg-white dark:bg-dark-800 p-5 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm";
const actionClass = "flex-1 min-w-[150px] flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-semibold border border-slate-300 dark:border-dark-600 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-dark-700 disabled:opacity-60 transition";

function RiskBar({ risk, threshold }: { risk: number; threshold: number }) {
  return (
    <div className="mt-5">
      <div className="flex justify-between text-sm mb-2">
        <span className="font-medium text-slate-600 dark:text-slate-300">Geri ödenmeme riski</span>
        <span className="font-bold text-slate-900 dark:text-white">{formatRisk(risk)}</span>
      </div>
      <div className="relative h-3 rounded-full bg-slate-200 dark:bg-dark-700" role="img" aria-label={`Risk ${formatRisk(risk)}, sınır ${formatPercent(threshold)}`}>
        <div className={`h-full rounded-full ${risk >= threshold ? "bg-red-500" : "bg-emerald-500"}`} style={{ width: `${Math.max(2, risk * 100)}%` }} />
        <div className="absolute -top-1 h-5 w-0.5 bg-slate-700 dark:bg-white" style={{ left: `${threshold * 100}%` }} />
      </div>
      <div className="relative h-5 mt-1 text-xs text-slate-500 dark:text-slate-400">
        <span className="absolute -translate-x-1/2 whitespace-nowrap" style={{ left: `${threshold * 100}%` }}>Sınır {formatPercent(threshold)}</span>
      </div>
    </div>
  );
}

const BURDEN = {
  ok: { label: "Taşınabilir görünüyor", tone: "text-emerald-700 dark:text-emerald-400" },
  watch: { label: "Dikkat: kira ve diğer borçlarla birlikte bütçenizi zorlayabilir", tone: "text-amber-700 dark:text-amber-400" },
  high: { label: "Yüksek: taksit gelirinizin yarısından fazlası", tone: "text-red-700 dark:text-red-400" },
};

/** A fixed rule next to the model: the model never sees interest, so it cannot judge this. */
function BurdenCard({ burden }: { burden: PaymentBurden }) {
  const money = (v: number) => `${Math.round(v).toLocaleString("tr-TR")} TL`;
  const look = BURDEN[burden.level];
  return (
    <section className={cardClass} aria-label="Taksit yükü">
      <h3 className="font-bold text-slate-800 dark:text-white">Taksit yükü</h3>
      <p className="mt-2 text-sm text-slate-700 dark:text-slate-200">
        Yayımlanan en düşük oranla ({burden.bank_name}, aylık %{burden.monthly_rate.toLocaleString("tr-TR")}, {burden.term} ay) aylık taksitiniz yaklaşık <strong>{money(burden.instalment)}</strong> olur.
        Bu, aylık gelirinizin ({money(burden.monthly_income)}) <strong>{formatPercent(burden.share)}</strong> kadarı.
      </p>
      <div className="mt-3 h-3 rounded-full bg-slate-200 dark:bg-dark-700" role="img" aria-label={`Taksit, gelirin ${formatPercent(burden.share)} kadarı`}>
        <div className={`h-full rounded-full ${burden.level === "high" ? "bg-red-500" : burden.level === "watch" ? "bg-amber-500" : "bg-emerald-500"}`} style={{ width: `${Math.min(100, Math.max(2, burden.share * 100))}%` }} />
      </div>
      <p className={`mt-2 text-sm font-semibold ${look.tone}`}>{look.label}.</p>
      <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
        Bankalar genelde tüm borç ödemelerinin gelirin yaklaşık yarısını geçmemesini bekler; bu yasal bir sınır değildir. Diğer borçlarınız hesaba katılmadı.
        Bu hesap modelin parçası değil, ayrı bir kuraldır: model faizi görmez.
      </p>
    </section>
  );
}

export default function ResultPanel({ result, formData, record }: { result: CreditEvaluationResponse; formData: ApplicationFormData; record: CustomerRecord | null }) {
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState("");

  const approved = result.decision === "Approved";
  const blocked = Boolean(result.fraud_analysis?.is_fraud);
  const recommendations = !approved && !blocked ? result.adverse_action?.recommendations ?? [] : [];

  const handleDownload = async () => {
    setDownloading(true);
    setDownloadError("");
    try {
      await downloadApplicationPdf(result.application_id);
    } catch (err: unknown) {
      setDownloadError(err instanceof Error ? err.message : "Rapor indirilemedi.");
    } finally {
      setDownloading(false);
    }
  };

  const look = blocked
    ? { icon: <ShieldAlert size={40} />, title: "Bilgileri Kontrol Edin", tone: "text-amber-600 dark:text-amber-400", bg: "bg-amber-100 dark:bg-amber-900/30" }
    : result.borderline
      ? { icon: <CircleHelp size={40} />, title: approved ? "Sınırda: Uygun Bulundu" : "Sınırda: Uygun Bulunmadı", tone: "text-amber-600 dark:text-amber-400", bg: "bg-amber-100 dark:bg-amber-900/30" }
    : approved
      ? { icon: <CheckCircle2 size={40} />, title: "Başvuru Uygun Bulundu", tone: "text-emerald-600 dark:text-emerald-400", bg: "bg-emerald-100 dark:bg-emerald-900/30" }
      : { icon: <XCircle size={40} />, title: "Başvuru Uygun Bulunmadı", tone: "text-red-600 dark:text-red-400", bg: "bg-red-100 dark:bg-red-900/30" };

  return (
    <div className="space-y-5">
      <section className={cardClass} aria-label="Sonuç">
        <div className="text-center">
          <div className={`w-20 h-20 mx-auto rounded-full flex items-center justify-center mb-3 ${look.bg} ${look.tone}`}>{look.icon}</div>
          <h2 className={`text-2xl font-black ${look.tone}`}>{look.title}</h2>
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{result.summary}</p>
        </div>

        {!blocked && <RiskBar risk={result.red_olasiligi} threshold={result.threshold} />}
        {!blocked && (
          <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
            Yani size benzer 100 kişiden yaklaşık <strong>{Math.min(99, Math.max(1, Math.round(result.red_olasiligi * 100)))}</strong> kişinin kredisini ödeyemediği tahmin ediliyor.
            {result.borderline && " Ek gelir belgesi sunmak veya biraz daha düşük tutar istemek sonucu değiştirebilir."}
          </p>
        )}

        {result.reasons.length > 0 && (
          <div className="mt-5">
            <h3 className="font-bold text-slate-800 dark:text-white mb-2">{blocked ? "Bulunan tutarsızlıklar" : "Öne çıkan etkenler"}</h3>
            <ul className="space-y-2">
              {result.reasons.map((reason) => (
                <li key={reason.text} className="flex gap-2.5 text-sm text-slate-700 dark:text-slate-200">
                  {reason.effect === "olumlu"
                    ? <ThumbsUp size={17} className="shrink-0 mt-0.5 text-emerald-600 dark:text-emerald-400" aria-label="Olumlu" />
                    : <ThumbsDown size={17} className="shrink-0 mt-0.5 text-red-600 dark:text-red-400" aria-label="Olumsuz" />}
                  <span>{reason.text}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {recommendations.length > 0 && (
          <div className="mt-5 p-4 rounded-xl bg-blue-50 dark:bg-blue-900/20 text-blue-900 dark:text-blue-100">
            <h3 className="font-bold mb-2">Genel öneriler</h3>
            <ul className="list-disc pl-5 space-y-1 text-sm">
              {recommendations.map((text) => <li key={text}>{text}</li>)}
            </ul>
          </div>
        )}

        <div className="mt-5 flex flex-wrap gap-2 print:hidden">
          <button onClick={handleDownload} disabled={downloading} className={actionClass}>
            {downloading ? <Loader2 size={16} className="animate-spin" /> : <Download size={16} />} Raporu İndir (PDF)
          </button>
          <button onClick={() => window.print()} className={actionClass}><Printer size={16} /> Yazdır</button>
        </div>
        {downloadError && <p role="alert" className="mt-2 text-sm text-red-600 dark:text-red-400">{downloadError}</p>}

        <p className="mt-4 text-xs text-slate-500 dark:text-slate-400">Bu sonuç bir tahmindir. Gerçek kredi kararını bankalar verir.</p>
      </section>

      {record && !blocked && (
        <section className={cardClass} aria-label="Gerçek sonuç">
          <h3 className="font-bold text-slate-800 dark:text-white">Gerçekte ne oldu?</h3>
          <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">
            Veri setine göre bu müşteri kredisini <strong>{record.defaulted ? "ödememiş" : "ödemiş"}</strong>.{" "}
            {record.defaulted !== approved ? "Model doğru tahmin etti." : "Model bu kez yanıldı."}
          </p>
        </section>
      )}

      {!blocked && result.payment_burden && <BurdenCard burden={result.payment_burden} />}
      {!blocked && <ScenarioSimulator key={`paths-${result.application_id}`} formData={formData} approved={approved} />}
      {approved && <LoanCalculator key={result.application_id} initialAmount={formData.currency === "TRY" ? formData.loan_amnt : ""} />}

      {result.shap_top_features && result.shap_top_features.length > 0 && (
        <details className={`${cardClass} print:hidden`}>
          <summary className="cursor-pointer font-bold text-slate-800 dark:text-white">Etkenlerin grafiği</summary>
          <ShapChart shapData={result.shap_top_features} method={result.explanation_method} />
        </details>
      )}
    </div>
  );
}
