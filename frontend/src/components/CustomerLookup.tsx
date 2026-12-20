import React, { useState } from "react";
import { Database, Loader2, Search, Shuffle } from "lucide-react";
import { fetchCustomerRecord } from "@/lib/api";
import { CustomerRecord } from "@/types";

function randomNumber(): string {
  let digits = String(1 + Math.floor(Math.random() * 9));
  while (digits.length < 11) digits += Math.floor(Math.random() * 10);
  return digits;
}

/** Simulated national ID lookup that returns a held-out record of the dataset. */
export default function CustomerLookup({ record, onFound }: { record: CustomerRecord | null; onFound: (record: CustomerRecord) => void }) {
  const [tckn, setTckn] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const search = async (number: string) => {
    if (number.length !== 11) {
      setError("11 haneli bir numara girin.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      onFound(await fetchCustomerRecord(number));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Kayıt getirilemedi.");
    } finally {
      setLoading(false);
    }
  };

  const searchRandom = () => {
    const number = randomNumber();
    setTckn(number);
    search(number);
  };

  return (
    <section aria-label="Müşteri sorgulama" className="bg-white dark:bg-dark-800 p-5 sm:p-6 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm print:hidden">
      <h2 className="font-bold text-lg text-slate-800 dark:text-white flex items-center gap-2"><Database size={20} className="text-brand-600" /> Müşteri Bilgilerini Getir</h2>
      <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 mb-4">Kimlik numarası girin, form veri setindeki bir müşteriyle otomatik dolsun.</p>
      <form onSubmit={(e) => { e.preventDefault(); search(tckn); }} noValidate className="flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[180px]">
          <label htmlFor="tckn" className="block text-sm font-semibold text-slate-700 dark:text-slate-200 mb-1">TC Kimlik No (TCKN)</label>
          <input
            id="tckn" type="text" inputMode="numeric" autoComplete="off" value={tckn} placeholder="Örn. 12345678901"
            onChange={(e) => { setTckn(e.target.value.replace(/\D/g, "").slice(0, 11)); setError(""); }}
            className="w-full px-4 py-2.5 rounded-xl bg-slate-50 dark:bg-dark-900 border border-slate-300 dark:border-dark-600 text-slate-900 dark:text-white focus:ring-2 focus:ring-brand-500 outline-none"
          />
        </div>
        <button type="submit" disabled={loading} className="flex items-center gap-2 px-5 py-2.5 bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white font-semibold rounded-xl transition">
          {loading ? <Loader2 size={18} className="animate-spin" /> : <Search size={18} />} Sorgula
        </button>
        <button type="button" onClick={searchRandom} disabled={loading} className="flex items-center gap-2 px-4 py-2.5 border border-slate-300 dark:border-dark-600 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-dark-700 disabled:opacity-60 font-semibold rounded-xl transition">
          <Shuffle size={18} /> Rastgele Müşteri
        </button>
      </form>
      {error && <p role="alert" className="mt-2 text-sm text-red-600 dark:text-red-400">{error}</p>}
      {record && !error && (
        <p role="status" className="mt-3 text-sm p-3 rounded-xl bg-emerald-50 dark:bg-emerald-900/20 text-emerald-800 dark:text-emerald-200">
          Veri setinin {record.record_no.toLocaleString("tr-TR")} numaralı kaydı getirildi. Değerlendirince modelin tahminiyle gerçek sonucu karşılaştırabilirsiniz. Veri seti dolar cinsinden olduğu için form dolara geçti.
        </p>
      )}
      <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">
        Bu bir simülasyondur: banka veya Findeks&apos;e bağlanılmaz, numara başvuruyla kaydedilmez. Gerçek kimlik numaranızı yazmayın. Getirilen kayıt, modelin eğitimde görmediği verilerdendir.
      </p>
    </section>
  );
}
