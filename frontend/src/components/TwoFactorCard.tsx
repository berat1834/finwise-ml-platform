"use client";

import React, { useState } from "react";
import { Copy, Download, Loader2, Smartphone } from "lucide-react";
import { disableTwoFactor, enableTwoFactor, startTwoFactor } from "@/lib/api";
import { saveFile } from "@/lib/download";
import { TwoFactorSetup } from "@/types";

const inputClass = "w-full px-3.5 py-2 rounded-xl bg-slate-50 dark:bg-dark-900 border border-slate-200 dark:border-dark-700 text-slate-900 dark:text-white text-sm outline-none focus:ring-2 focus:ring-brand-500";
const primary = "px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white text-sm font-semibold flex items-center gap-2";
const secondary = "px-4 py-2 rounded-xl border border-slate-300 dark:border-dark-600 text-sm font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-dark-700 flex items-center gap-2";
const label = "block text-xs font-semibold text-slate-600 dark:text-slate-300 mb-1";

/** Turning two-step verification on (QR code, check code, recovery codes) and off. */
export default function TwoFactorCard({ enabled, codesLeft, onChanged }: { enabled: boolean; codesLeft: number; onChanged: () => void }) {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<TwoFactorSetup | null>(null);
  const [recovery, setRecovery] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const run = async (action: () => Promise<void>) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "İşlem yapılamadı.");
    } finally {
      setBusy(false);
    }
  };

  const begin = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      setSetup(await startTwoFactor(password));
      setPassword("");
      setCode("");
    });
  };

  const confirm = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      setRecovery((await enableTwoFactor(code)).recovery_codes);
      setSetup(null);
      setCode("");
    });
  };

  const turnOff = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      await disableTwoFactor(password, code);
      setPassword("");
      setCode("");
      setNotice("İki adımlı doğrulama kapatıldı. Artık yalnızca şifrenizle giriş yapılır.");
      onChanged();
    });
  };

  // Already on while the recovery codes are shown, before the profile is reloaded
  const on = enabled || recovery !== null;
  const recoveryText = recovery ? `FinWise kurtarma kodları\nHer kod yalnızca bir kez çalışır. Telefonunuza erişemezseniz giriş sırasında doğrulama kodu yerine bunlardan birini yazın.\n\n${recovery.join("\n")}\n` : "";

  return (
    <section aria-label="İki adımlı doğrulama" className="p-4 bg-slate-50 dark:bg-dark-900 rounded-xl space-y-3 text-sm">
      <div className="flex items-start justify-between gap-3">
        <div className="flex gap-3">
          <div className="p-2.5 bg-white dark:bg-dark-800 rounded-xl text-brand-500 shadow-sm h-fit"><Smartphone size={20} /></div>
          <div>
            <p className="font-semibold text-slate-800 dark:text-white">İki adımlı doğrulama</p>
            <p className="text-xs text-slate-500">Şifrenize ek olarak telefonunuzdaki doğrulama uygulamasının ürettiği 6 haneli kod istenir. Şifreniz çalınsa bile hesabınıza girilemez.</p>
          </div>
        </div>
        <span className={`px-3 py-1 text-xs font-bold rounded-full whitespace-nowrap ${on ? "bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400" : "bg-slate-200 dark:bg-dark-700 text-slate-600 dark:text-slate-300"}`}>{on ? "Açık" : "Kapalı"}</span>
      </div>

      {recovery && (
        <div className="p-4 rounded-xl bg-amber-50 dark:bg-amber-900/20 text-amber-900 dark:text-amber-100 space-y-3">
          <p className="font-semibold">İki adımlı doğrulama açıldı. Kurtarma kodlarınızı şimdi kaydedin; bir daha gösterilmeyecek.</p>
          <p className="text-xs">Telefonunuzu kaybederseniz giriş sırasında doğrulama kodu yerine bunlardan birini yazarsınız. Her kod bir kez çalışır.</p>
          <ul className="grid grid-cols-2 gap-2 font-mono text-sm">{recovery.map((c) => <li key={c} className="px-2 py-1 rounded bg-white dark:bg-dark-800 text-slate-900 dark:text-white">{c}</li>)}</ul>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={secondary} onClick={() => { void navigator.clipboard?.writeText(recoveryText); setNotice("Kodlar kopyalandı."); }}><Copy size={14} /> Kopyala</button>
            <button type="button" className={secondary} onClick={() => saveFile(new Blob([recoveryText], { type: "text/plain;charset=utf-8" }), "finwise-kurtarma-kodlari.txt")}><Download size={14} /> Dosya olarak indir</button>
            <button type="button" className={primary} onClick={() => { setRecovery(null); onChanged(); }}>Kaydettim</button>
          </div>
        </div>
      )}

      {!enabled && !setup && !recovery && (
        <form onSubmit={begin} aria-label="İki adımlı doğrulamayı aç" className="space-y-3">
          <p className="text-xs text-slate-600 dark:text-slate-300">Telefonunuza önce Google Authenticator, Microsoft Authenticator gibi ücretsiz bir doğrulama uygulaması kurun.</p>
          <div>
            <label htmlFor="tfa-start-password" className={label}>Mevcut şifreniz</label>
            <input id="tfa-start-password" type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} className={inputClass} />
          </div>
          <button type="submit" disabled={busy} className={primary}>{busy && <Loader2 size={14} className="animate-spin" />} Kurulumu başlat</button>
        </form>
      )}

      {setup && (
        <form onSubmit={confirm} aria-label="Doğrulama uygulamasını bağla" className="space-y-3">
          <ol className="list-decimal pl-5 space-y-1 text-slate-700 dark:text-slate-200">
            <li>Doğrulama uygulamasında &quot;QR kod tara&quot; seçeneğiyle aşağıdaki kodu okutun.</li>
            <li>Tarayamıyorsanız &quot;kurulum anahtarı gir&quot; seçeneğine alttaki anahtarı yazın.</li>
            <li>Uygulamada FinWise için görünen 6 haneli kodu yazıp onaylayın.</li>
          </ol>
          <div className="flex flex-wrap items-center gap-4">
            {/* A data URI made by the server: next/image would add nothing */}
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={setup.qr} alt="FinWise iki adımlı doğrulama QR kodu" width={180} height={180} className="rounded-lg bg-white p-1" />
            <div className="min-w-0">
              <p className={label}>Kurulum anahtarı</p>
              <code className="block break-all font-mono text-sm text-slate-900 dark:text-white">{setup.secret.match(/.{1,4}/g)?.join(" ")}</code>
            </div>
          </div>
          <div className="max-w-xs">
            <label htmlFor="tfa-enable-code" className={label}>Uygulamadaki 6 haneli kod</label>
            <input id="tfa-enable-code" required inputMode="numeric" autoComplete="one-time-code" maxLength={7} value={code} onChange={(e) => setCode(e.target.value)} className={`${inputClass} tracking-widest`} />
          </div>
          <div className="flex gap-2">
            <button type="submit" disabled={busy} className={primary}>{busy && <Loader2 size={14} className="animate-spin" />} Doğrula ve aç</button>
            <button type="button" className={secondary} onClick={() => setSetup(null)}>Vazgeç</button>
          </div>
        </form>
      )}

      {enabled && !recovery && (
        <form onSubmit={turnOff} aria-label="İki adımlı doğrulamayı kapat" className="space-y-3">
          <p className="text-xs text-slate-600 dark:text-slate-300">Kalan kurtarma kodu: <strong>{codesLeft}</strong>. Hiç kalmadıysa ve telefonunuza erişemiyorsanız bir yöneticiden sıfırlamasını isteyin.</p>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor="tfa-off-password" className={label}>Mevcut şifreniz</label>
              <input id="tfa-off-password" type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} className={inputClass} />
            </div>
            <div>
              <label htmlFor="tfa-off-code" className={label}>Doğrulama kodu veya kurtarma kodu</label>
              <input id="tfa-off-code" required autoComplete="one-time-code" value={code} onChange={(e) => setCode(e.target.value)} className={inputClass} />
            </div>
          </div>
          <button type="submit" disabled={busy} className={secondary}>{busy && <Loader2 size={14} className="animate-spin" />} İki adımlı doğrulamayı kapat</button>
        </form>
      )}

      {error && <p role="alert" className="text-red-600 dark:text-red-400 text-xs font-medium">{error}</p>}
      {notice && <p role="status" className="text-emerald-600 dark:text-emerald-400 text-xs font-medium">{notice}</p>}
    </section>
  );
}
