import React from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell, ReferenceLine } from "recharts";
import { featureLabel } from "@/lib/labels";
import { ShapFeature } from "@/types";

export default function ShapChart({ shapData, method }: { shapData: ShapFeature[]; method?: string }) {
  const data = shapData.map((f) => ({ name: featureLabel(f.feature), etki: f.contribution }));

  return (
    <div className="pt-3">
      <p className="text-sm text-slate-600 dark:text-slate-300">
        <span className="text-red-600 dark:text-red-400 font-semibold">Kırmızı</span> çubuklar riski artıran,{" "}
        <span className="text-emerald-600 dark:text-emerald-400 font-semibold">yeşil</span> çubuklar azaltan etkenlerdir. Uzun çubuk, güçlü etki demektir.
      </p>
      <ResponsiveContainer width="100%" height={220}>
        <BarChart data={data} layout="vertical" margin={{ top: 10, right: 10, left: 10, bottom: 0 }}>
          <XAxis type="number" hide />
          <YAxis dataKey="name" type="category" width={140} tick={{ fill: "#64748b", fontSize: 12 }} axisLine={false} tickLine={false} />
          <Tooltip cursor={{ fill: "transparent" }} formatter={(value) => [Number(value) > 0 ? "Riski artırıyor" : "Riski azaltıyor", ""]} separator="" />
          <ReferenceLine x={0} stroke="#cbd5e1" />
          <Bar dataKey="etki" barSize={14}>
            {data.map((entry) => <Cell key={entry.name} fill={entry.etki < 0 ? "#10b981" : "#ef4444"} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
      {method !== "shap" && (
        <p className="text-xs text-slate-500 dark:text-slate-400">Etkiler genel kurallarla yaklaşık hesaplanır; modelin iç hesabını birebir göstermez.</p>
      )}
    </div>
  );
}
