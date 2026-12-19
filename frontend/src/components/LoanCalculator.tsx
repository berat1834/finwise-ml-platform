import React, { useState } from "react";
import { Calculator, Loader2 } from "lucide-react";
import { getBankOffers } from "@/lib/api";
import { BankOffersResponse } from "@/types";

const TERMS = [12, 24, 36];
const formatTl = (value: number) => `${Math.round(value).toLocaleString("tr-TR")} TL`;

/** Example instalments in TL; independent from the dollar amounts of the application. */
export default function LoanCalculator({ risk }: { risk: number }) {
  const [amount, setAmount] = useState("");
  const [term, setTerm] = useState(36);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [offers, setOffers] = useState<BankOffersResponse | null>(null);

  const calculate = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setOffers(null);
    try {
      setOffers(await getBankOffers({ amount, term_months: term, risk_score: risk }));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Hesaplanamadı. Lütfen tekrar deneyin.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="bg-white dark:bg-dark-800 p-5 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm print:hidden">
      <h3 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
        <Calculator size={18} className="text-brand-500" /> Örnek Taksit Hesaplama
      </h3>
      <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 mb-4">
        Türk lirası tutar girin, aylık taksitin yaklaşık ne olacağını görün. Örnek oranlar kullanılır, bankaların güncel teklifi değildir.
      </p>
      <form onSubmit={calculate} noValidate className="flex flex-wrap items-end gap-3">
        <div className="flex-1 min-w-[130px]">
          <label htmlFor="calc-amount" className="block text-sm font-semibold text-slate-700 dark:text-slate-200 mb-1">Tutar (TL)</label>
          <input id="calc-amount" type="number" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value)} placeholder="Örn. 100000" className="w-full px-3 py-2 rounded-xl bg-slate-50 dark:bg-dark-900 border border-slate-300 dark:border-dark-600 text-slate-900 dark:text-white focus:ring-2 focus:ring-brand-500 outline-none" />
        </div>
        <div>
          <label htmlFor="calc-term" className="block text-sm font-semibold text-slate-700 dark:text-slate-200 mb-1">Vade</label>
          <select id="calc-term" value={term} onChange={(e) => setTerm(Number(e.target.value))} className="px-3 py-2 rounded-xl bg-slate-50 dark:bg-dark-900 border border-slate-300 dark:border-dark-600 text-slate-900 dark:text-white focus:ring-2 focus:ring-brand-500 outline-none">
            {TERMS.map((t) => <option key={t} value={t}>{t} ay</option>)}
          </select>
        </div>
        <button type="submit" disabled={loading} className="px-4 py-2 bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white font-semibold rounded-xl transition">
          {loading ? <Loader2 size={18} className="animate-spin" aria-label="Hesaplanıyor" /> : "Hesapla"}
        </button>
      </form>
      {error && <p role="alert" className="mt-3 text-sm text-red-600 dark:text-red-400">{error}</p>}

      {offers && (
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="text-slate-500 dark:text-slate-400 border-b border-slate-200 dark:border-dark-700">
              <tr><th className="py-2 pr-2 font-medium">Banka (örnek)</th><th className="py-2 pr-2 font-medium">Aylık taksit</th><th className="py-2 font-medium">Toplam ödeme*</th></tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-dark-700 text-slate-700 dark:text-slate-200">
              {offers.offers.map((offer) => (
                <tr key={offer.bank_id}>
                  <td className="py-2 pr-2">{offer.bank_name}</td>
                  <td className="py-2 pr-2 font-bold">{formatTl(offer.monthly_installment)}</td>
                  <td className="py-2">{formatTl(offer.total_repayment + offer.processing_fee)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">* Dosya masrafı dahil. {offers.disclaimer}</p>
        </div>
      )}
    </section>
  );
}
