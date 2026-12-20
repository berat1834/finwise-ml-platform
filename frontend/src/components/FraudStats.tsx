import React from "react";
import { formatPercent } from "@/lib/labels";
import { FraudStatistics } from "@/types";

/** What the consistency rules stopped. They flag contradictions; they do not prove fraud. */
export default function FraudStats({ stats, formatDate }: { stats: FraudStatistics; formatDate: (value: string) => string }) {
  const most = Math.max(1, ...stats.rules.map((r) => r.count));
  return (
    <section className="bg-white dark:bg-dark-800 p-5 sm:p-6 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm text-sm text-slate-700 dark:text-slate-200" aria-label="Dolandırıcılık (fraud) istatistikleri">
      <h2 className="text-lg font-bold text-slate-800 dark:text-white">Dolandırıcılık (fraud) istatistikleri</h2>
      <p className="text-slate-600 dark:text-slate-300 mb-4">Birbiriyle çelişen bilgiler içeren başvurular modele gönderilmeden durdurulur. Bu kontrol sabit kurallarla yapılır; dolandırıcılık kanıtı değil, inceleme uyarısıdır.</p>

      <p><strong className="text-2xl text-slate-900 dark:text-white tabular-nums">{stats.blocked}</strong> şüpheli başvuru durduruldu. Toplam {stats.total_applications} başvurunun {formatPercent(stats.blocked_rate)} kadarı.</p>

      <h3 className="mt-5 mb-2 font-semibold text-slate-800 dark:text-white">Neden durduruldu?</h3>
      <ul className="space-y-3">
        {stats.rules.map((rule) => (
          <li key={rule.code}>
            <div className="flex justify-between gap-3"><span>{rule.title}</span><span className="font-semibold tabular-nums">{rule.count}</span></div>
            <div className="mt-1 h-2 rounded bg-slate-100 dark:bg-dark-900" aria-hidden="true"><div className="h-full rounded bg-blue-600" style={{ width: `${(rule.count / most) * 100}%` }} /></div>
          </li>
        ))}
      </ul>

      {stats.recent.length > 0 && (
        <>
          <h3 className="mt-5 mb-1 font-semibold text-slate-800 dark:text-white">Son durdurulanlar</h3>
          <ul className="divide-y divide-slate-100 dark:divide-dark-700">
            {stats.recent.map((item) => (
              <li key={item.application_id} className="py-2">
                <span className="font-semibold">Başvuru {item.application_id}</span> <span className="text-slate-500 dark:text-slate-400">({formatDate(item.created_at)})</span>: {item.reasons.join(" ")}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
