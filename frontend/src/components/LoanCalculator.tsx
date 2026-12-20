import React, { useState } from "react";
import { Calculator, ExternalLink, Loader2 } from "lucide-react";
import { getBankOffers } from "@/lib/api";
import { formatMoney } from "@/lib/currency";
import { BankOffersResponse } from "@/types";

const TERMS = [6, 12, 18, 24, 36];
const formatTl = (value: number) => formatMoney(value, "TRY");
const formatRate = (value: number) => `%${value.toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

function BankLink({ url, name, label }: { url: string; name: string; label: string }) {
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" aria-label={`${name}: ${label} (yeni sekmede açılır)`} className="inline-flex items-center gap-1 font-semibold text-brand-700 dark:text-brand-300 hover:underline">
      {label} <ExternalLink size={14} aria-hidden="true" />
    </a>
  );
}

/** Instalments at the rates the banks publish; applying happens on the bank's own site. */
export default function LoanCalculator({ initialAmount = "" }: { initialAmount?: string }) {
  const [amount, setAmount] = useState(initialAmount);
  const [term, setTerm] = useState(12);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<BankOffersResponse | null>(null);

  const calculate = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");
    setResult(null);
    try {
      setResult(await getBankOffers({ amount, term_months: term }));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Hesaplanamadı. Lütfen tekrar deneyin.");
    } finally {
      setLoading(false);
    }
  };

  const checkedAt = result && new Date(`${result.checked_at}T00:00:00`).toLocaleDateString("tr-TR", { day: "numeric", month: "long", year: "numeric" });

  return (
    <section aria-label="Banka seçenekleri" className="bg-white dark:bg-dark-800 p-5 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm print:hidden">
      <h3 className="font-bold text-slate-800 dark:text-white flex items-center gap-2">
        <Calculator size={18} className="text-brand-500" /> Banka Seçenekleri
      </h3>
      <p className="text-sm text-slate-600 dark:text-slate-300 mt-1 mb-4">
        Bankaların kendi sitelerinde yayımladığı oranlarla aylık taksiti karşılaştırın, sonra bankanın sayfasına geçin.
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

      {result && (
        <div className="mt-4 space-y-4 text-sm text-slate-700 dark:text-slate-200">
          {result.stale && (
            <p role="status" className="p-3 rounded-xl bg-amber-50 dark:bg-amber-900/20 text-amber-900 dark:text-amber-100">
              Oranlar en son {checkedAt} tarihinde kontrol edildi, değişmiş olabilir.
            </p>
          )}
          <ul className="space-y-3">
            {result.offers.map((offer) => (
              <li key={offer.bank_id} className="p-3 rounded-xl bg-slate-50 dark:bg-dark-900">
                <div className="flex flex-wrap justify-between gap-x-3">
                  <span className="font-bold text-slate-900 dark:text-white">{offer.bank_name}</span>
                  <span className="font-bold text-slate-900 dark:text-white tabular-nums">Ayda {formatTl(offer.monthly_installment)}</span>
                </div>
                <p className="mt-1">Aylık faiz {formatRate(offer.monthly_interest_rate)} · Toplam {formatTl(offer.total_repayment)}</p>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 mb-2">{offer.condition}.</p>
                <BankLink url={offer.url} name={offer.bank_name} label="Bankanın sayfasına git" />
              </li>
            ))}
          </ul>
          <div>
            <h4 className="font-semibold">Bu tutar ve vade için oranını yayımlamayan bankalar</h4>
            <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-2">
              {result.other_banks.map((bank) => <li key={bank.bank_id}><BankLink url={bank.url} name={bank.bank_name} label={bank.bank_name} /></li>)}
            </ul>
          </div>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Oranlar {checkedAt} tarihinde bankaların sitelerinden alındı. Taksite vergiler (KKDF ve BSMV), toplama tahsis ücreti dahildir; sigorta dahil değildir. Kesin oranı ve kararı banka verir.
          </p>
        </div>
      )}
    </section>
  );
}
