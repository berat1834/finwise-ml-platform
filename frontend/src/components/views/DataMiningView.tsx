"use client";

import React, { useEffect, useState } from "react";
import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { AlertCircle, Loader2 } from "lucide-react";
import { getMiningReport } from "@/lib/api";
import LimitExplorer from "@/components/LimitExplorer";
import { featureLabel, valueLabel } from "@/lib/labels";
import { MiningReport } from "@/types";

const number = (value: number) => value.toLocaleString("tr-TR");
const decimal = (value: number, digits = 3) => value.toLocaleString("tr-TR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
const spread = (mean: number, std: number, digits = 3) => `${decimal(mean, digits)} ± ${decimal(std, digits)}`;
/** "Ev=kirada" -> "ev: kirada" */
const itemLabel = (item: string) => { const [name, value] = item.split("="); return `${name.toLocaleLowerCase("tr-TR")}: ${value}`; };
const percent = (value: number, digits = 0) => `%${(value * 100).toLocaleString("tr-TR", { minimumFractionDigits: digits, maximumFractionDigits: digits })}`;

function Section({ step, title, term, intro, children }: { step: number; title: string; term: string; intro: string; children: React.ReactNode }) {
  return (
    <section className="bg-white dark:bg-dark-800 p-5 sm:p-6 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm">
      <h2 className="text-xl font-bold text-slate-800 dark:text-white">{step}. {title} <span className="text-sm font-medium text-slate-500 dark:text-slate-400">({term})</span></h2>
      <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 mb-5 max-w-3xl">{intro}</p>
      {children}
    </section>
  );
}

/** Horizontal bars in one colour; every value is printed, so no tooltip is needed. */
function Bars({ title, rows, max, digits = 0 }: { title: string; rows: { label: string; value: number; note?: string }[]; max: number; digits?: number }) {
  return (
    <div>
      <h3 className="font-semibold text-slate-800 dark:text-white mb-2">{title}</h3>
      <dl className="space-y-2">
        {rows.map((row) => (
          <div key={row.label} title={row.note} className="grid grid-cols-[8.5rem_1fr_3.5rem] items-center gap-2 text-sm">
            <dt className="text-slate-600 dark:text-slate-300">{row.label}</dt>
            <div className="h-4" aria-hidden="true">
              <div className="h-full rounded-r bg-blue-600 dark:bg-blue-500" style={{ width: `${(row.value / max) * 100}%` }} />
            </div>
            <dd className="text-right font-semibold text-slate-800 dark:text-white tabular-nums">{percent(row.value, digits)}</dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

function Table({ head, rows, highlight }: { head: string[]; rows: (string | number)[][]; highlight?: number }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm text-left">
        <thead className="border-b border-slate-200 dark:border-dark-700 text-slate-500 dark:text-slate-400">
          <tr>{head.map((h, i) => <th key={h} scope="col" className={`py-2 pr-4 font-medium ${i ? "text-right" : ""}`}>{h}</th>)}</tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-dark-700 text-slate-700 dark:text-slate-200">
          {rows.map((row, r) => (
            <tr key={r} className={r === highlight ? "bg-brand-50 dark:bg-brand-900/20 font-semibold" : ""}>
              {row.map((cell, i) => <td key={i} className={`py-2.5 pr-4 ${i ? "text-right tabular-nums" : ""}`}>{cell}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Fact({ value, label }: { value: string; label: string }) {
  return (
    <div className="p-4 rounded-xl bg-slate-50 dark:bg-dark-900">
      <p className="text-2xl font-bold text-slate-800 dark:text-white">{value}</p>
      <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">{label}</p>
    </div>
  );
}

function certainRuleExists(rules: MiningReport["rules"]) {
  return rules[0]?.conditions.some((c) => c.includes("kirada oturuyor")) ?? false;
}

export default function DataMiningView() {
  const [report, setReport] = useState<MiningReport | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let ignore = false;
    getMiningReport()
      .then((data) => { if (!ignore) setReport(data); })
      .catch((err: unknown) => { if (!ignore) setError(err instanceof Error ? err.message : "Bilgiler yüklenemedi."); });
    return () => { ignore = true; };
  }, []);

  if (error) {
    return <p role="alert" className="p-4 rounded-xl bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 flex items-center gap-2"><AlertCircle size={18} /> {error}</p>;
  }
  if (!report) {
    return <div className="py-20 flex justify-center"><Loader2 className="animate-spin text-brand-600" size={32} aria-label="Yükleniyor" /></div>;
  }

  const { dataset, preparation, patterns, rules, associations, segments, comparison, evaluation } = report;
  const cv = report.cross_validation;
  const cvUsed = cv.items.find((c) => c.in_use);
  // The decision tree's strongest rule is "loan over 31% of income and renting"
  const agree = ["Ev=kirada", "Kredi/gelir=%30 üstü"].every((item) => associations.items[0]?.items.includes(item)) && certainRuleExists(rules);
  const { tn, fp, fn, tp } = evaluation.confusion;
  const inUse = comparison.findIndex((c) => c.in_use);
  const best = [...comparison].sort((a, b) => b.roc_auc - a.roc_auc)[0];
  const equal = comparison.reduce((a, b) => (b.income_equality > a.income_equality ? b : a));
  const used = comparison[inUse];
  const toRows = (rows: MiningReport["patterns"]["home"]) =>
    rows.map((r) => ({ label: valueLabel(r.group), value: r.default_rate, note: `${number(r.count)} kayıt` }));
  const certainRule = rules.find((r) => r.default_rate === 1);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Veri Madenciliği</h1>
        <p className="text-slate-600 dark:text-slate-300 mt-1 max-w-3xl">Geçmiş {number(dataset.rows)} kredi kaydından hangi bilgileri, hangi adımlarla çıkardığımız. Bu sayfadaki tüm sayılar veri setinden ve kullanılan modelden hesaplanmıştır.</p>
      </header>

      <Section step={1} title="Veriyi tanıma" term="Veri Keşfi" intro="Her kayıt bir kişiye verilmiş krediyi ve bu kredinin ödenip ödenmediğini gösterir.">
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <Fact value={number(dataset.rows)} label="kredi kaydı" />
          <Fact value={String(dataset.columns)} label="bilgi (sütun)" />
          <Fact value={percent(dataset.default_rate, 1)} label="kredisini ödememiş" />
          <Fact value={number(Object.values(dataset.missing).reduce((a, b) => a + b, 0))} label="eksik değer" />
        </div>
        <p className="mt-4 text-sm text-slate-600 dark:text-slate-300">Kaynak: Kaggle, &quot;Credit Risk Dataset&quot;. Yayımlayan kişi verinin simüle edildiğini belirtiyor; gerçek müşterilere ait değildir.</p>
      </Section>

      <Section step={2} title="Veriyi hazırlama" term="Ön İşleme" intro="Ham veri hatalı ve eksik değerler içerir. Model eğitilmeden önce şu adımlar uygulanır.">
        <ol className="space-y-3 text-sm text-slate-700 dark:text-slate-200 list-decimal pl-5">
          <li><strong>Tekrarlar:</strong> Birbirinin aynısı olan {number(dataset.duplicates)} satır silindi. Aynı kayıt hem eğitimde hem testte olsaydı başarı olduğundan yüksek görünebilirdi.</li>
          <li><strong>Aykırı değerler:</strong> 100 yaş üstü veya 60 yıldan uzun çalışma gibi {preparation.outliers_removed} hatalı kayıt çıkarıldı. Geriye {number(preparation.rows_after_cleaning)} kayıt kaldı.</li>
          <li><strong>Eksik değerler:</strong> {Object.entries(dataset.missing).map(([name, count]) => `${featureLabel(name).toLocaleLowerCase("tr-TR")}: ${number(count)}`).join(", ")}. Modelde kullanılan sayısal boşluklar ortanca değerle dolduruldu.</li>
          <li><strong>Veri sızıntısı önlendi:</strong> {preparation.dropped_columns.map((c) => featureLabel(c).toLocaleLowerCase("tr-TR")).join(" ve ")} çıkarıldı; bunlar karar verildikten sonra belli olan bilgilerdir.</li>
          <li><strong>Yeni bilgiler türetildi:</strong> yaş grubu, gelirin krediye oranı ve çalışma düzeni ({preparation.derived_columns.length} yeni sütun).</li>
          <li><strong>Veri bölündü:</strong> {number(preparation.train)} kayıt eğitim, {number(preparation.validation)} doğrulama, {number(preparation.test)} test için ayrıldı.</li>
        </ol>
      </Section>

      <Section step={3} title="Örüntüleri bulma" term="Keşifsel Analiz" intro="Çubuklar, her gruptaki kişilerin yüzde kaçının kredisini ödemediğini gösterir.">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-x-10 gap-y-8">
          <Bars title="Kredinin yıllık gelire oranı" rows={toRows(patterns.loan_ratio)} max={0.8} />
          <Bars title="Gelir grubu" rows={toRows(patterns.income)} max={0.8} />
          <Bars title="Ev durumu" rows={toRows(patterns.home)} max={0.8} />
          <Bars title="Kredi amacı" rows={toRows(patterns.intent)} max={0.8} />
        </div>
      </Section>

      <Section step={4} title="Kural çıkarma" term="Karar Ağacı" intro="Karar ağacı veriyi adım adım bölerek 'eğer … ise' biçiminde, herkesin okuyabileceği kurallar üretir.">
        <Table
          head={["Eğer müşterinin…", "Kayıt", "Ödememe oranı"]}
          rows={rules.map((r) => [r.conditions.join(" ve "), number(r.count), percent(r.default_rate)])}
        />
        {certainRule && (
          <p className="mt-4 text-sm p-4 rounded-xl bg-blue-50 dark:bg-blue-900/20 text-blue-900 dark:text-blue-100">
            <strong>Dikkat çeken bulgu:</strong> İlk kuraldaki {number(certainRule.count)} kişinin tamamı kredisini ödememiş. Gerçek hayatta istisnasız bir kural çok nadirdir; bu, verinin en azından kısmen yapay üretildiğini düşündürür.
          </p>
        )}
      </Section>

      <Section step={5} title="Birliktelik kuralları" term="Apriori" intro={`Her kayıt "kirada", "kredi gelirin %30'undan fazla" gibi maddelere çevrildi. Apriori algoritması birlikte sık görülen madde gruplarını buldu; burada kredisini ödememekle birlikte görülenler var. Verideki genel ödememe oranı ${percent(associations.base_rate, 1)}.`}>
        <Table
          head={["Bu maddeler birlikteyse…", "Kişi", "Destek", "Güven", "Lift"]}
          rows={associations.items.map((r) => [r.items.map(itemLabel).join(" + "), number(r.count), percent(r.support, 1), percent(r.confidence), `${decimal(r.lift, 1)} kat`])}
        />
        <ul className="mt-3 text-xs text-slate-500 dark:text-slate-400 space-y-1">
          <li><strong>Destek:</strong> tüm kayıtların yüzde kaçında hem bu maddeler var hem kredi ödenmemiş (en az {percent(associations.min_support)}). <strong>Güven:</strong> bu maddelere sahip olanların yüzde kaçı ödememiş (en az {percent(associations.min_confidence)}).</li>
          <li><strong>Lift:</strong> ödememe ihtimali genel orandan kaç kat yüksek; 1 fark yok demektir. Bir madde eklemek güveni artırmıyorsa o kural gösterilmez. Toplam {associations.found} kural bulundu, en güçlü {associations.items.length} tanesi listelendi.</li>
        </ul>
        {agree && <p className="mt-4 text-sm p-4 rounded-xl bg-blue-50 dark:bg-blue-900/20 text-blue-900 dark:text-blue-100">
          <strong>İki yöntem aynı sonuca vardı:</strong> Apriori&apos;nin en güçlü kuralı ({associations.items[0]?.items.map(itemLabel).join(" + ")}), karar ağacının bulduğu ilk kuralla aynı gruba işaret ediyor. Birbirinden bağımsız iki yöntemin aynı örüntüyü bulması, bu örüntünün tesadüf olmadığını gösterir.
        </p>}
      </Section>

      <Section step={6} title="Müşteri grupları" term="Kümeleme, K-Means" intro={`Benzer müşteriler, kredinin ödenip ödenmediği bilgisi verilmeden ${segments.k} gruba ayrıldı. Ödememe oranı yalnızca sonradan eklendi.`}>
        <Table
          head={["Grup", "Kişi", "Ort. yaş", "Yıllık gelir", "Çalışma", "Kredi", "Kredi/gelir", "Ödememe"]}
          rows={segments.items.map((s, i) => [
            `Grup ${i + 1}`, number(s.count), s.age, `${number(s.income)} $`, `${s.employment.toLocaleString("tr-TR")} yıl`, `${number(s.amount)} $`, percent(s.ratio), percent(s.default_rate),
          ])}
        />
        <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
          Gelir ve kredi ortanca, diğerleri ortalamadır. Grup sayısı, 3 ile 6 arasında en iyi ayrımı veren değerdir (silhouette {segments.silhouette.toLocaleString("tr-TR")}; 1&apos;e yakın olması net ayrım demektir, burada gruplar kısmen iç içedir).
        </p>
      </Section>

      <Section step={7} title="Yöntemleri karşılaştırma" term="Sınıflandırma" intro={`Beş yöntem aynı veriyle eğitildi ve hiç görmedikleri ${number(preparation.test)} kayıtta denendi.`}>
        <Table
          head={["Yöntem", "Doğruluk", "Kesinlik", "Yakalama", "F1", "ROC-AUC", "Gelir eşitliği"]}
          highlight={inUse}
          rows={comparison.map((c) => [
            c.in_use ? `${c.name} ✓ kullanılan` : c.name, percent(c.accuracy, 1), percent(c.precision, 1), percent(c.recall, 1), percent(c.f1, 1), c.roc_auc.toLocaleString("tr-TR", { minimumFractionDigits: 3, maximumFractionDigits: 3 }), percent(c.income_equality),
          ])}
        />
        <ul className="mt-3 text-xs text-slate-500 dark:text-slate-400 space-y-1">
          <li><strong>Kesinlik (precision):</strong> &quot;Ödemez&quot; denenlerin kaçı gerçekten ödemedi. <strong>Yakalama (recall):</strong> ödemeyenlerin kaçı önceden fark edildi.</li>
          <li><strong>ROC-AUC:</strong> Riskli ile risksizi ayırma gücü; 0,5 yazı tura, 1 kusursuz. <strong>Gelir eşitliği:</strong> en düşük gelirlilerin onay oranının en yüksek gelirlilerinkine oranı. {used.name} uygulamadaki {percent(report.threshold)} sınırıyla, diğerleri standart %50 sınırıyla ölçüldü.</li>
        </ul>
        <p className="mt-4 text-sm p-4 rounded-xl bg-blue-50 dark:bg-blue-900/20 text-blue-900 dark:text-blue-100">
          <strong>Neden {used.name}?</strong> {best.in_use ? "Riskliyi risksizden en iyi ayıran yöntem bu" : `Ayırma gücünde en iyi yöntem ${best.name}`} ve verdiği yüzde gerçek orana yakın (bkz. 8. adım).
          {!equal.in_use && ` Bedeli de var: gelir eşitliği ${percent(used.income_equality)}; "${equal.name}" yönteminde ${percent(equal.income_equality)}. Yaygın kabul sınırı %80'dir. Düşük gelirliler daha az onay alır, çünkü veri setinde kredilerini daha sık ödememişler.`}
        </p>

        <h3 className="mt-8 font-semibold text-slate-800 dark:text-white">Sonuç şans eseri mi? (Çapraz doğrulama)</h3>
        <p className="mt-1 mb-3 text-sm text-slate-600 dark:text-slate-300 max-w-3xl">Tek bir bölmeyle ölçülen başarı, test kayıtları kolay ya da zor denk geldiği için yanıltıcı olabilir. Eğitim ve doğrulama kayıtları ({number(cv.records)}) {cv.folds} parçaya bölündü; her yöntem {cv.folds} kez, her seferinde başka bir parçada denendi. Test kayıtlarına bu sırada hiç dokunulmadı.</p>
        <Table
          head={["Yöntem", "ROC-AUC", "F1", "Yakalama", "Doğruluk"]}
          highlight={cv.items.findIndex((c) => c.in_use)}
          rows={[
            ...cv.items.map((c) => [c.in_use ? `${c.name} ✓ kullanılan` : c.name, spread(c.roc_auc_mean, c.roc_auc_std), spread(c.f1_mean, c.f1_std), `${percent(c.recall_mean, 1)} ± ${decimal(c.recall_std * 100, 1)}`, `${percent(c.accuracy_mean, 1)} ± ${decimal(c.accuracy_std * 100, 1)}`]),
            [`${cv.baseline.name} (karşılaştırma ölçütü)`, decimal(cv.baseline.roc_auc_mean), decimal(cv.baseline.f1_mean), percent(cv.baseline.recall_mean, 1), percent(cv.baseline.accuracy_mean, 1)],
          ]}
        />
        <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">&quot;±&quot; sonraki sayı standart sapmadır: parçadan parçaya ne kadar oynadığı. Yakalama ve doğruluk sapması yüzde puandır.</p>
        {cvUsed && (
          <p className="mt-4 text-sm p-4 rounded-xl bg-blue-50 dark:bg-blue-900/20 text-blue-900 dark:text-blue-100">
            <strong>Sonuç:</strong> {cvUsed.name} ortalamada en iyi ayırma gücünü verdi (ROC-AUC {spread(cvUsed.roc_auc_mean, cvUsed.roc_auc_std)}); sapma küçük, yani başarı tesadüf değil. &quot;Herkese onay ver&quot; demek bile {percent(cv.baseline.accuracy_mean, 1)} doğruluk getirir ama hiçbir riskli kişiyi yakalamaz. Bu yüzden doğruluk tek başına yeterli bir ölçü değildir.
          </p>
        )}
      </Section>

      <Section step={8} title="Modeli değerlendirme" term="Performans Ölçümü" intro="Kullanılan modelin test kayıtlarındaki doğru ve yanlış tahminleri.">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-10">
          <div>
            <h3 className="font-semibold text-slate-800 dark:text-white mb-2">Karışıklık matrisi</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-sm border-separate border-spacing-1 text-center">
                <thead><tr><td /><th scope="col" className="py-1 font-medium text-slate-600 dark:text-slate-300">Model: öder</th><th scope="col" className="py-1 font-medium text-slate-600 dark:text-slate-300">Model: ödemez</th></tr></thead>
                <tbody>
                  {([["Gerçekte ödedi", tn, fp, true], ["Gerçekte ödemedi", fn, tp, false]] as const).map(([label, left, right, leftCorrect]) => (
                    <tr key={label}>
                      <th scope="row" className="pr-2 text-left font-medium text-slate-600 dark:text-slate-300">{label}</th>
                      {[{ value: left, ok: leftCorrect }, { value: right, ok: !leftCorrect }].map((cell) => (
                        <td key={String(cell.ok)} className={`p-4 rounded-lg ${cell.ok ? "bg-blue-100 dark:bg-blue-900/40" : "bg-slate-100 dark:bg-dark-900"}`}>
                          <span className="block text-xl font-bold text-slate-900 dark:text-white">{number(cell.value)}</span>
                          <span className="text-xs text-slate-600 dark:text-slate-300">{cell.ok ? "✓ doğru" : "✕ yanlış"}</span>
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">{number(tn + fp + fn + tp)} kaydın {number(tn + tp)} tanesi doğru tahmin edildi.</p>
          </div>

          <div>
            <h3 className="font-semibold text-slate-800 dark:text-white mb-2">ROC eğrisi</h3>
            <ResponsiveContainer width="100%" height={240}>
              <LineChart data={evaluation.roc} margin={{ top: 5, right: 10, bottom: 20, left: 0 }}>
                <CartesianGrid stroke="#94a3b8" strokeOpacity={0.2} />
                <XAxis dataKey="fpr" type="number" domain={[0, 1]} tickFormatter={(v) => percent(v)} tick={{ fill: "#64748b", fontSize: 12 }} label={{ value: "Yanlış alarm oranı", position: "insideBottom", offset: -12, fill: "#64748b", fontSize: 12 }} />
                <YAxis type="number" domain={[0, 1]} tickFormatter={(v) => percent(v)} tick={{ fill: "#64748b", fontSize: 12 }} width={48} />
                <ReferenceLine segment={[{ x: 0, y: 0 }, { x: 1, y: 1 }]} stroke="#94a3b8" strokeDasharray="4 4" />
                <Tooltip formatter={(value) => [percent(Number(value)), "Yakalanan riskli kredi"]} labelFormatter={(v) => `Yanlış alarm: ${percent(Number(v))}`} contentStyle={{ borderRadius: 8, fontSize: 12, color: "#0f172a" }} />
                <Line dataKey="tpr" stroke="#2563eb" strokeWidth={2} dot={false} activeDot={{ r: 5 }} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
            <p className="text-sm text-slate-600 dark:text-slate-300">Eğri, kesikli çizgiden (yazı tura) ne kadar yukarıdaysa model o kadar iyidir.</p>
          </div>
        </div>

        <div className="mt-8 max-w-2xl">
          <h3 className="font-semibold text-slate-800 dark:text-white mb-1">Verilen yüzde gerçekle uyuşuyor mu?</h3>
          <p className="mb-2 text-sm text-slate-600 dark:text-slate-300">Model birine &quot;%25 riskli&quot; diyorsa, böyle 100 kişiden 25&apos;i gerçekten ödememiş olmalı.</p>
          <Table
            head={["Risk grubu", "Kişi", "Modelin tahmini", "Gerçekte ödemeyen"]}
            rows={evaluation.calibration.map((b) => [b.band, number(b.count), percent(b.predicted), percent(b.actual)])}
          />
        </div>

        <div className="mt-8 max-w-2xl">
          <Bars
            title="Hangi bilgi ne kadar önemli?"
            digits={1}
            max={Math.max(...evaluation.importance.map((i) => i.importance), 0.01)}
            rows={evaluation.importance.map((i) => ({ label: featureLabel(i.feature), value: i.importance }))}
          />
          <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">Bilgi karıştırılıp bozulduğunda doğruluk kaç puan düşüyor (permütasyon önemi).</p>
        </div>
      </Section>

      <Section step={9} title="Onay sınırını seçme" term="Maliyet Analizi" intro={`Model yalnızca risk yüzdesini verir; kime onay verileceğini sınır belirler. Aşağıda sınırı değiştirip ${number(preparation.test)} test kaydında ne olacağını deneyin. Bu deneme uygulamadaki sınırı değiştirmez.`}>
        <LimitExplorer limits={report.limits} current={report.threshold} />
      </Section>

      <p className="text-xs text-slate-500 dark:text-slate-400">Model sürümü {report.model_version} · Hesaplanma tarihi {new Date(report.generated_at).toLocaleDateString("tr-TR")}</p>
    </div>
  );
}
