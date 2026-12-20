"use client";

import React, { useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { formatPercent } from "@/lib/labels";
import { LimitOutcome } from "@/types";

const number = (value: number) => Math.round(value).toLocaleString("tr-TR");
const millions = (value: number) => `${(value / 1_000_000).toLocaleString("tr-TR", { maximumFractionDigits: 1 })} mn`;

/** Shows what moving the approval limit would have earned or cost on the test records. */
export default function LimitExplorer({ limits, current }: { limits: LimitOutcome[]; current: number }) {
  const [limit, setLimit] = useState(current);
  const [gain, setGain] = useState(10);
  const [loss, setLoss] = useState(60);

  const rows = limits.map((row) => ({ ...row, net: (row.paid_amount * gain - row.lost_amount * loss) / 100 }));
  const selected = rows.find((r) => r.limit === limit) ?? rows[0];
  const best = rows.reduce((a, b) => (b.net > a.net ? b : a));
  const inputClass = "mt-1 w-full accent-brand-600";

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-10">
      <div className="space-y-5 text-sm text-slate-700 dark:text-slate-200">
        <div>
          <label htmlFor="limit-slider" className="font-semibold">Onay sınırı: riski {formatPercent(limit)} altında olan onaylanır</label>
          <input id="limit-slider" type="range" min={0} max={rows.length - 1} step={1} value={rows.indexOf(selected)} aria-valuetext={formatPercent(limit)} onChange={(e) => setLimit(rows[Number(e.target.value)].limit)} className={inputClass} />
        </div>
        <dl className="grid grid-cols-2 gap-3">
          {([
            ["Onaylanan kişi", number(selected.approved)],
            ["Onaylanıp ödemeyen", number(selected.missed)],
            ["Boşuna reddedilen", number(selected.good_rejected)],
            ["Tahmini net sonuç", `${number(selected.net)} $`],
          ] as const).map(([label, value]) => (
            <div key={label} className="p-3 rounded-xl bg-slate-50 dark:bg-dark-900">
              <dd className="text-xl font-bold text-slate-900 dark:text-white tabular-nums">{value}</dd>
              <dt className="text-slate-600 dark:text-slate-300">{label}</dt>
            </div>
          ))}
        </dl>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label htmlFor="gain-slider">Ödenen kredide kazanç: %{gain}</label>
            <input id="gain-slider" type="range" min={2} max={30} value={gain} onChange={(e) => setGain(Number(e.target.value))} className={inputClass} />
          </div>
          <div>
            <label htmlFor="loss-slider">Ödenmeyen kredide kayıp: %{loss}</label>
            <input id="loss-slider" type="range" min={10} max={100} step={5} value={loss} onChange={(e) => setLoss(Number(e.target.value))} className={inputClass} />
          </div>
        </div>
        <p className="text-xs text-slate-500 dark:text-slate-400">Kazanç ve kayıp oranları varsayımdır, veri setinde yoktur. Değiştirip sonucun nasıl oynadığını görebilirsiniz.</p>
      </div>

      <div>
        <h3 className="font-semibold text-slate-800 dark:text-white mb-2">Her sınırda tahmini net sonuç ($)</h3>
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={rows} margin={{ top: 20, right: 12, bottom: 20, left: 0 }}>
            <CartesianGrid stroke="#94a3b8" strokeOpacity={0.2} />
            <XAxis dataKey="limit" type="number" domain={[0, 1]} tickFormatter={formatPercent} tick={{ fill: "#64748b", fontSize: 12 }} label={{ value: "Onay sınırı", position: "insideBottom", offset: -12, fill: "#64748b", fontSize: 12 }} />
            <YAxis tickFormatter={millions} tick={{ fill: "#64748b", fontSize: 12 }} width={58} />
            <ReferenceLine x={limit} stroke="#64748b" strokeDasharray="4 4" label={{ value: "Seçilen", position: "top", fill: "#64748b", fontSize: 12 }} />
            <Tooltip formatter={(value) => [`${number(Number(value))} $`, "Net sonuç"]} labelFormatter={(v) => `Sınır ${formatPercent(Number(v))}`} contentStyle={{ borderRadius: 8, fontSize: 12, color: "#0f172a" }} />
            <Line dataKey="net" stroke="#2563eb" strokeWidth={2} dot={false} activeDot={{ r: 5 }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
        <p className="text-sm text-slate-600 dark:text-slate-300">
          Bu varsayımlarla en yüksek net sonuç <strong>{formatPercent(best.limit)}</strong> sınırında. Uygulama <strong>{formatPercent(current)}</strong> sınırını kullanır; bu değer kazanca göre değil, riskli krediyi yakalama ile boşuna ret arasındaki dengeye (F1) göre seçildi.
        </p>
      </div>
    </div>
  );
}
