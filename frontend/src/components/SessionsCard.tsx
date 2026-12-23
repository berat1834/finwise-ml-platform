"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Loader2, MonitorSmartphone } from "lucide-react";
import { closeOtherSessions, closeSession, getSessions } from "@/lib/api";
import { LoginSession } from "@/types";

const when = (value: string) => new Date(/[zZ]$/.test(value) ? value : `${value}Z`).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" });
const small = "px-3 py-1.5 rounded-lg text-xs font-semibold border border-slate-300 dark:border-dark-600 text-slate-700 dark:text-slate-200 hover:bg-white dark:hover:bg-dark-700 disabled:opacity-50";

/** Devices where the account is signed in; any of them can be signed out from here. */
export default function SessionsCard() {
  const [sessions, setSessions] = useState<LoginSession[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const load = useCallback(async () => setSessions((await getSessions()).sessions), []);

  useEffect(() => {
    const timer = setTimeout(() => { load().catch(() => setMessage({ ok: false, text: "Oturumlar yüklenemedi." })); }, 0);
    return () => clearTimeout(timer);
  }, [load]);

  const act = async (action: () => Promise<string>) => {
    setBusy(true);
    setMessage(null);
    try {
      const text = await action();
      await load();
      setMessage({ ok: true, text });
    } catch (err: unknown) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "İşlem yapılamadı." });
    } finally {
      setBusy(false);
    }
  };

  const others = (sessions ?? []).filter((s) => !s.current).length;

  return (
    <section aria-label="Açık oturumlar" className="p-4 bg-slate-50 dark:bg-dark-900 rounded-xl text-sm space-y-3">
      <div className="flex gap-3">
        <div className="p-2.5 bg-white dark:bg-dark-800 rounded-xl text-brand-500 shadow-sm h-fit"><MonitorSmartphone size={20} /></div>
        <div>
          <p className="font-semibold text-slate-800 dark:text-white">Açık oturumlar</p>
          <p className="text-xs text-slate-500">Hesabınızın açık olduğu cihazlar. Tanımadığınız bir oturumu kapatın ve şifrenizi değiştirin.</p>
        </div>
      </div>

      {sessions === null ? <Loader2 className="animate-spin text-brand-500" size={18} aria-label="Yükleniyor" /> : (
        <ul className="divide-y divide-slate-200 dark:divide-dark-700">
          {sessions.map((s) => (
            <li key={s.id} className="py-2.5 flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-semibold text-slate-800 dark:text-white">{s.device}{s.current && <span className="ml-2 px-2 py-0.5 rounded-full bg-brand-100 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300 text-xs">Bu cihaz</span>}</p>
                <p className="text-xs text-slate-500 dark:text-slate-400">{s.ip ? `IP ${s.ip} · ` : ""}Giriş {when(s.created_at)} · Son etkinlik {when(s.last_seen_at)}</p>
              </div>
              {!s.current && (
                <button type="button" className={small} disabled={busy} onClick={() => act(async () => { await closeSession(s.id); return `${s.device} oturumu kapatıldı.`; })}>Oturumu kapat</button>
              )}
            </li>
          ))}
        </ul>
      )}

      {others > 0 && (
        <button type="button" className={small} disabled={busy} onClick={() => act(async () => `${await closeOtherSessions()} oturum kapatıldı.`)}>Diğer tüm oturumları kapat ({others})</button>
      )}
      {message && <p role={message.ok ? "status" : "alert"} className={`text-xs font-medium ${message.ok ? "text-emerald-600 dark:text-emerald-400" : "text-red-600 dark:text-red-400"}`}>{message.text}</p>}
    </section>
  );
}
