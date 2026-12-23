"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Loader2, UserPlus } from "lucide-react";
import { createUser, getApplicationsHistory, getAuditLog, getFraudStats, getUsers, overrideDecision, updateUser } from "@/lib/api";
import BatchEvaluation from "@/components/BatchEvaluation";
import FraudStats from "@/components/FraudStats";
import { asCurrency, formatMoney } from "@/lib/currency";
import { formatRisk } from "@/lib/labels";
import { useAuthStore } from "@/lib/store";
import { AdminUser, Application, AuditEntry, FraudStatistics } from "@/types";

const ROLES = [
  { value: "analyst", label: "Kullanıcı" },
  { value: "manager", label: "Kredi yöneticisi" },
  { value: "admin", label: "Yönetici" },
];

const EVENTS: Record<string, string> = {
  auth_login_success: "Giriş yaptı",
  auth_login_failed: "Hatalı giriş denemesi",
  auth_login_blocked: "Çok deneme nedeniyle giriş engellendi",
  auth_register_success: "Hesap oluşturdu",
  auth_register_denied: "Kayıt denemesi reddedildi",
  auth_change_password_success: "Şifresini değiştirdi",
  auth_change_password_failed_wrong_current: "Şifre değiştiremedi (mevcut şifre yanlış)",
  auth_update_profile_success: "E-postasını güncelledi",
  auth_change_username_success: "Kullanıcı adını değiştirdi",
  auth_two_factor_enabled: "İki adımlı doğrulamayı açtı",
  auth_two_factor_disabled: "İki adımlı doğrulamayı kapattı",
  auth_session_closed: "Bir oturumunu kapattı",
  auth_other_sessions_closed: "Diğer oturumlarını kapattı",
  auth_account_deleted: "Hesabını sildi",
  auth_change_username_failed_wrong_password: "Kullanıcı adını değiştiremedi (şifre yanlış)",
  auth_admin_create_user_success: "Kullanıcı ekledi",
  auth_admin_update_user: "Kullanıcı bilgisini değiştirdi",
  prediction_created: "Başvuru değerlendirdi",
  prediction_fraud_blocked: "Tutarsız bilgili başvuru engellendi",
  manual_override: "Kararı değiştirdi",
  decision_confirmed: "Kararı onayladı",
  batch_evaluated: "Toplu değerlendirme yaptı",
  history_delete: "Başvuru sildi",
  history_clear: "Geçmişi temizledi",
};

const cardClass = "bg-white dark:bg-dark-800 p-5 sm:p-6 rounded-2xl border border-slate-200 dark:border-dark-700 shadow-sm";
const inputClass = "w-full px-3 py-2 rounded-xl bg-slate-50 dark:bg-dark-900 border border-slate-300 dark:border-dark-600 text-slate-900 dark:text-white focus:ring-2 focus:ring-brand-500 outline-none";
const smallButton = "px-3 py-1.5 rounded-lg text-sm font-semibold border border-slate-300 dark:border-dark-600 text-slate-700 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-dark-700 disabled:opacity-50 transition whitespace-nowrap";
const headClass = "py-2 pr-4 font-medium whitespace-nowrap";

// The API sends UTC times without a zone marker
const formatDate = (value: string | null | undefined) =>
  value ? new Date(`${value}Z`).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" }) : "Hiç";

const applicantName = (a: Application) => (!a.applicant_name || a.applicant_name.startsWith("Başvuru #") ? `Başvuru ${a.id}` : a.applicant_name);

export default function AdminView({ onChanged }: { onChanged?: () => void }) {
  const currentUser = useAuthStore((s) => s.username);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [applications, setApplications] = useState<Application[]>([]);
  const [waiting, setWaiting] = useState<Application[]>([]);
  const [onlyWaiting, setOnlyWaiting] = useState(false);
  const [audit, setAudit] = useState<AuditEntry[]>([]);
  const [fraud, setFraud] = useState<FraudStatistics | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const [newUser, setNewUser] = useState({ username: "", email: "", password: "", role: "analyst" });
  const [passwordFor, setPasswordFor] = useState<AdminUser | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [overrideFor, setOverrideFor] = useState<Application | null>(null);
  const [reason, setReason] = useState("");

  const load = useCallback(async () => {
    const [u, a, w, l, f] = await Promise.all([getUsers(), getApplicationsHistory(50), getApplicationsHistory(50, true), getAuditLog(), getFraudStats()]);
    setUsers(u);
    setApplications(a.applications);
    setWaiting(w.applications);
    setAudit(l);
    setFraud(f);
  }, []);

  useEffect(() => {
    const timer = setTimeout(() => {
      load()
        .catch((err: unknown) => setMessage({ ok: false, text: err instanceof Error ? err.message : "Bilgiler yüklenemedi." }))
        .finally(() => setLoading(false));
    }, 0);
    return () => clearTimeout(timer);
  }, [load]);

  /** Runs one change, then refreshes the lists so the screen always shows stored data. */
  const run = async (action: () => Promise<unknown>, success: string): Promise<boolean> => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await load();
      onChanged?.();
      setMessage({ ok: true, text: success });
      return true;
    } catch (err: unknown) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "İşlem yapılamadı." });
      return false;
    } finally {
      setBusy(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const ok = await run(() => createUser(newUser), `${newUser.username} hesabı oluşturuldu.`);
    if (ok) setNewUser({ username: "", email: "", password: "", role: "analyst" });
  };

  const handlePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!passwordFor) return;
    const ok = await run(() => updateUser(passwordFor.id, { new_password: newPassword }), `${passwordFor.username} için yeni şifre kaydedildi.`);
    if (ok) {
      setPasswordFor(null);
      setNewPassword("");
    }
  };

  const handleOverride = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!overrideFor) return;
    const decision = overrideFor.decision === "Approved" ? "REDDEDİLDİ" : "ONAYLANDI";
    const ok = await run(() => overrideDecision(overrideFor.id, decision, reason), `${applicantName(overrideFor)} için karar değiştirildi.`);
    if (ok) {
      setOverrideFor(null);
      setReason("");
    }
  };

  const confirmDecision = (a: Application) =>
    run(() => overrideDecision(a.id, a.decision === "Approved" ? "ONAYLANDI" : "REDDEDİLDİ", "Sınırdaki karar incelendi ve onaylandı"), `${applicantName(a)} için karar onaylandı.`);

  const listed = onlyWaiting ? waiting : applications;

  if (loading) {
    return <div className="py-20 flex justify-center"><Loader2 className="animate-spin text-brand-600" size={32} aria-label="Yükleniyor" /></div>;
  }

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-bold text-slate-800 dark:text-white">Yönetim</h1>
        <p className="text-sm text-slate-600 dark:text-slate-300 mt-1">Bu ekranı yalnızca yöneticiler görür. Kullanıcıları, tüm başvuruları ve yapılan işlemleri buradan izleyin.</p>
      </header>

      {message && (
        <p role={message.ok ? "status" : "alert"} className={`p-4 rounded-xl flex items-center gap-2 text-sm ${message.ok ? "bg-emerald-50 dark:bg-emerald-900/20 text-emerald-800 dark:text-emerald-200" : "bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300"}`}>
          {message.ok ? <CheckCircle2 size={18} /> : <AlertCircle size={18} />} {message.text}
        </p>
      )}

      <section className={cardClass} aria-label="Kullanıcılar">
        <h2 className="text-lg font-bold text-slate-800 dark:text-white mb-3">Kullanıcılar ({users.length})</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left text-slate-700 dark:text-slate-200">
            <thead className="border-b border-slate-200 dark:border-dark-700 text-slate-500 dark:text-slate-400">
              <tr>{["Kullanıcı adı", "Yetki", "Başvuru", "Son giriş", "Durum", "İşlem"].map((h) => <th key={h} scope="col" className={headClass}>{h}</th>)}</tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-dark-700">
              {users.map((user) => {
                const self = user.username === currentUser;
                return (
                  <tr key={user.id}>
                    <td className="py-2.5 pr-4 font-semibold">{user.username}{self && " (siz)"}</td>
                    <td className="py-2.5 pr-4">
                      <select aria-label={`${user.username} yetkisi`} value={user.role} disabled={self || busy} onChange={(e) => run(() => updateUser(user.id, { role: e.target.value }), `${user.username} yetkisi değiştirildi.`)} className="px-2 py-1 rounded-lg bg-slate-50 dark:bg-dark-900 border border-slate-300 dark:border-dark-600 disabled:opacity-60">
                        {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                      </select>
                    </td>
                    <td className="py-2.5 pr-4 tabular-nums">{user.application_count}</td>
                    <td className="py-2.5 pr-4 whitespace-nowrap">{formatDate(user.last_login)}</td>
                    <td className="py-2.5 pr-4">{user.is_active ? "Açık" : "Kapalı"}</td>
                    <td className="py-2.5">
                      {self ? <span className="text-slate-500 dark:text-slate-400">Ayarlar ekranını kullanın</span> : (
                        <div className="flex gap-2">
                          <button className={smallButton} disabled={busy} onClick={() => { setPasswordFor(user); setNewPassword(""); }}>Yeni şifre ver</button>
                          {user.two_factor_enabled && (
                            <button className={smallButton} disabled={busy} title="Telefonunu kaybeden ve kurtarma kodu kalmayan kullanıcı için" onClick={() => run(() => updateUser(user.id, { reset_two_factor: true }), `${user.username} için iki adımlı doğrulama sıfırlandı; açık oturumları kapatıldı.`)}>İki adımlı doğrulamayı sıfırla</button>
                          )}
                          <button className={smallButton} disabled={busy} onClick={() => run(() => updateUser(user.id, { is_active: !user.is_active }), user.is_active ? `${user.username} hesabı kapatıldı.` : `${user.username} hesabı açıldı.`)}>
                            {user.is_active ? "Hesabı kapat" : "Hesabı aç"}
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {passwordFor && (
          <form onSubmit={handlePassword} className="mt-4 p-4 rounded-xl bg-slate-50 dark:bg-dark-900 flex flex-wrap items-end gap-3">
            <div className="flex-1 min-w-[220px]">
              <label htmlFor="reset-password" className="block text-sm font-semibold text-slate-700 dark:text-slate-200 mb-1">{passwordFor.username} için yeni şifre</label>
              <input id="reset-password" type="text" autoComplete="off" required value={newPassword} onChange={(e) => setNewPassword(e.target.value)} className={inputClass} />
            </div>
            <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white font-semibold">Kaydet</button>
            <button type="button" onClick={() => setPasswordFor(null)} className={smallButton}>Vazgeç</button>
            <p className="w-full text-xs text-slate-500 dark:text-slate-400">En az 10 karakter; büyük harf, küçük harf ve rakam içermeli. Kullanıcının açık oturumu kapanır.</p>
          </form>
        )}

        <form onSubmit={handleCreate} className="mt-6 pt-5 border-t border-slate-200 dark:border-dark-700">
          <h3 className="font-semibold text-slate-800 dark:text-white mb-3 flex items-center gap-2"><UserPlus size={18} /> Yeni kullanıcı ekle</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
            <div><label htmlFor="new-username" className="block text-sm mb-1 text-slate-700 dark:text-slate-200">Kullanıcı adı</label><input id="new-username" required minLength={3} maxLength={80} autoComplete="off" value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} className={inputClass} /></div>
            <div><label htmlFor="new-email" className="block text-sm mb-1 text-slate-700 dark:text-slate-200">E-posta</label><input id="new-email" type="email" required maxLength={120} autoComplete="off" value={newUser.email} onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} className={inputClass} /></div>
            <div><label htmlFor="new-user-password" className="block text-sm mb-1 text-slate-700 dark:text-slate-200">Şifre</label><input id="new-user-password" type="text" required autoComplete="off" value={newUser.password} onChange={(e) => setNewUser({ ...newUser, password: e.target.value })} className={inputClass} /></div>
            <div><label htmlFor="new-role" className="block text-sm mb-1 text-slate-700 dark:text-slate-200">Yetki</label><select id="new-role" value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })} className={inputClass}>{ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}</select></div>
            <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white font-semibold">Ekle</button>
          </div>
          <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">Kullanıcı: yalnızca kendi başvuruları. Kredi yöneticisi: tüm başvurular. Yönetici: ayrıca bu ekran.</p>
        </form>
      </section>

      <section className={cardClass} aria-label="Tüm başvurular">
        <h2 className="text-lg font-bold text-slate-800 dark:text-white">Tüm başvurular</h2>
        <p className="text-sm text-slate-600 dark:text-slate-300 mb-3">Herkesin en güncel 50 başvurusu. Modelin kararını gerekçe yazarak değiştirebilirsiniz.</p>
        <label className="mb-4 w-fit flex items-center gap-2 text-sm font-semibold text-slate-700 dark:text-slate-200 cursor-pointer">
          <input type="checkbox" checked={onlyWaiting} onChange={(e) => setOnlyWaiting(e.target.checked)} className="h-4 w-4 accent-brand-600" />
          Yalnızca sınırda olup inceleme bekleyenler ({waiting.length})
        </label>

        {overrideFor && (
          <form onSubmit={handleOverride} className="mb-4 p-4 rounded-xl bg-slate-50 dark:bg-dark-900 flex flex-wrap items-end gap-3">
            <div className="flex-1 min-w-[240px]">
              <label htmlFor="override-reason" className="block text-sm font-semibold text-slate-700 dark:text-slate-200 mb-1">
                {applicantName(overrideFor)}: karar &quot;{overrideFor.decision === "Approved" ? "Uygun değil" : "Uygun"}&quot; olacak. Gerekçeniz nedir?
              </label>
              <input id="override-reason" required minLength={5} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Örn. Ek gelir belgesi sunuldu" className={inputClass} />
            </div>
            <button type="submit" disabled={busy} className="px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 disabled:opacity-60 text-white font-semibold">Kararı değiştir</button>
            <button type="button" onClick={() => setOverrideFor(null)} className={smallButton}>Vazgeç</button>
          </form>
        )}

        {listed.length === 0 ? <p className="py-6 text-center text-slate-500 dark:text-slate-400">{onlyWaiting ? "İnceleme bekleyen başvuru yok." : "Henüz başvuru yok."}</p> : (
          <div className="overflow-auto max-h-[480px]">
            <table className="w-full text-sm text-left text-slate-700 dark:text-slate-200">
              <thead className="border-b border-slate-200 dark:border-dark-700 text-slate-500 dark:text-slate-400">
                <tr>{["Başvuru", "Değerlendiren", "Tarih", "Tutar", "Risk", "Karar", "İşlem"].map((h) => <th key={h} scope="col" className={headClass}>{h}</th>)}</tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-dark-700">
                {listed.map((a) => (
                  <tr key={a.id}>
                    <td className="py-2.5 pr-4 font-semibold">{applicantName(a)}</td>
                    <td className="py-2.5 pr-4">{a.evaluated_by ?? "—"}</td>
                    <td className="py-2.5 pr-4 whitespace-nowrap">{formatDate(a.created_at)}</td>
                    <td className="py-2.5 pr-4 whitespace-nowrap tabular-nums">{formatMoney(a.loan_amnt ?? 0, asCurrency(a.currency))}</td>
                    <td className="py-2.5 pr-4 tabular-nums">{formatRisk(a.risk_score ?? 0)}</td>
                    <td className="py-2.5 pr-4 whitespace-nowrap">{a.decision === "Approved" ? "✓ Uygun" : "✕ Uygun değil"}{a.is_overridden && " (elle değiştirildi)"}{a.needs_review && " (sınırda)"}</td>
                    <td className="py-2.5">
                      <div className="flex gap-2">
                        {a.needs_review && <button className={smallButton} disabled={busy} onClick={() => confirmDecision(a)}>Kararı onayla</button>}
                        <button className={smallButton} disabled={busy} onClick={() => { setOverrideFor(a); setReason(""); }}>Değiştir</button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {fraud && <FraudStats stats={fraud} formatDate={formatDate} />}

      <BatchEvaluation />

      <section className={cardClass} aria-label="Son işlemler">
        <h2 className="text-lg font-bold text-slate-800 dark:text-white">Son işlemler</h2>
        <p className="text-sm text-slate-600 dark:text-slate-300 mb-3">Sistemde kimin ne yaptığının kaydı. Bu ekrandan silinemez.</p>
        <ul className="divide-y divide-slate-100 dark:divide-dark-700 text-sm text-slate-700 dark:text-slate-200 max-h-[360px] overflow-auto">
          {audit.map((entry) => (
            <li key={entry.id} className="py-2 flex flex-wrap gap-x-3">
              <span className="w-32 text-slate-500 dark:text-slate-400 tabular-nums">{formatDate(entry.created_at)}</span>
              <span className="font-semibold">{entry.username ?? "Bilinmeyen"}</span>
              <span>{EVENTS[entry.event_type] ?? entry.event_type}{entry.application_id ? ` (başvuru ${entry.application_id})` : ""}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
