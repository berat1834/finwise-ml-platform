"use client";

import React, { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { CreditCard, ShieldCheck, TrendingUp, Wallet, LogOut, Loader2, Moon, Sun, History, RefreshCw, X } from "lucide-react";
import { getApplicationsHistory, getDashboardStats, getHealth, getUserProfile, login, loginTwoFactor, signOut } from "@/lib/api";
import { asCurrency, formatMoney } from "@/lib/currency";
import { formatPercent, formatRisk } from "@/lib/labels";
import { Application, DashboardStats } from "@/types";
import ApplicationForm from "@/components/ApplicationForm";
import ModelAnalysisView from "@/components/views/ModelAnalysisView";
import DataMiningView from "@/components/views/DataMiningView";
import AdminView from "@/components/views/AdminView";
import ReportsView from "@/components/views/ReportsView";
import SettingsView from "@/components/views/SettingsView";
import { useTheme } from "next-themes";
import { useAuthStore } from "@/lib/store";
import RegisterForm from "@/components/RegisterForm";

const TABS = [
  { id: "dashboard", label: "Başvuru" },
  { id: "mining", label: "Veri Madenciliği" },
  { id: "model", label: "Model Sağlığı" },
  { id: "reports", label: "Raporlar" },
  { id: "settings", label: "Ayarlar" },
  { id: "admin", label: "Yönetim" },
] as const;
type TabId = (typeof TABS)[number]["id"];

const emptySubscribe = () => () => {};

export default function Dashboard() {
  const { username: authUsername, role, isAuthenticated, login: authLogin, logout, initialize, setUser } = useAuthStore();
  const { theme, setTheme } = useTheme();
  const mounted = useSyncExternalStore(emptySubscribe, () => true, () => false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [activeTab, setActiveTab] = useState<TabId>("dashboard");
  // Display only; the backend checks the role on every request
  const isAdmin = role === "admin";
  const isStaff = isAdmin || role === "manager";
  // An applicant sees only their own application; analyses and reports are the bank's
  const STAFF_TABS = ["mining", "model", "reports"];
  const tabs = TABS.filter((tab) => (tab.id !== "admin" || isAdmin) && (!STAFF_TABS.includes(tab.id) || isStaff));
  
  // Login State
  const [authView, setAuthView] = useState<'login' | 'register'>('login');
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loginError, setLoginError] = useState("");
  const [isLoggingIn, setIsLoggingIn] = useState(false);

  // Data State
  const [healthStatus, setHealthStatus] = useState<'loading' | 'up' | 'down'>('loading');

  // The counter remounts the form, so the same record can be opened again
  const [opened, setOpened] = useState<{ application: Application | null; count: number }>({ application: null, count: 0 });

  const [dashboardStats, setDashboardStats] = useState<DashboardStats | null>(null);
  const [historyData, setHistoryData] = useState<Application[]>([]);
  const [historyError, setHistoryError] = useState("");
  const [historyLoading, setHistoryLoading] = useState(false);

  useEffect(() => {
    initialize();
  }, [initialize]);

  const fetchData = useCallback(async () => {
    setIsRefreshing(true);
    const [health, stats] = await Promise.allSettled([getHealth(), getDashboardStats()]);
    setHealthStatus(health.status === "fulfilled" && health.value.status === "up" ? "up" : "down");
    if (stats.status === "fulfilled") setDashboardStats(stats.value);
    setIsRefreshing(false);
  }, []);

  useEffect(() => {
    if (!isAuthenticated) return;
    const timer = setTimeout(fetchData, 0);
    return () => clearTimeout(timer);
  }, [isAuthenticated, fetchData]);

  // After a page reload only the token is known
  useEffect(() => {
    if (!isAuthenticated || authUsername) return;
    getUserProfile().then((p) => setUser(p.username, p.role)).catch(() => undefined);
  }, [isAuthenticated, authUsername, setUser]);

  const loadHistory = async () => {
    setHistoryLoading(true);
    setHistoryError("");
    try {
      setHistoryData((await getApplicationsHistory(50)).applications);
    } catch (err: unknown) {
      setHistoryError(err instanceof Error ? err.message : "Geçmiş yüklenemedi.");
    } finally {
      setHistoryLoading(false);
    }
  };

  const [challenge, setChallenge] = useState("");
  const [code, setCode] = useState("");

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsLoggingIn(true);
    setLoginError("");
    try {
      const res = challenge ? await loginTwoFactor(challenge, code) : await login(username, password);
      if (res.two_factor_required && res.challenge) {
        setChallenge(res.challenge);
        setCode("");
      } else if (res.access_token) {
        setChallenge("");
        setActiveTab("dashboard"); // a new session starts on the application form
        authLogin(res.access_token, res.username ?? username, res.role ?? "analyst");
        // fetchData is called by the useEffect watching isAuthenticated
      }
    } catch (err: unknown) {
      setLoginError(err instanceof Error ? err.message : "Giriş yapılamadı.");
    } finally {
      setIsLoggingIn(false);
    }
  };

  // Inactivity Auto-Logout (5 minutes)
  useEffect(() => {
    if (!isAuthenticated) return;

    let inactivityTimer: NodeJS.Timeout;

    const resetTimer = () => {
      clearTimeout(inactivityTimer);
      // 5 minutes = 300,000 ms
      inactivityTimer = setTimeout(() => {
        void signOut();
      }, 5 * 60 * 1000);
    };

    // Events that denote activity
    window.addEventListener("mousemove", resetTimer);
    window.addEventListener("keydown", resetTimer);
    window.addEventListener("click", resetTimer);
    window.addEventListener("scroll", resetTimer, true);

    resetTimer(); // initialize

    return () => {
      clearTimeout(inactivityTimer);
      window.removeEventListener("mousemove", resetTimer);
      window.removeEventListener("keydown", resetTimer);
      window.removeEventListener("click", resetTimer);
      window.removeEventListener("scroll", resetTimer, true);
    };
  }, [isAuthenticated, logout]);

  if (!isAuthenticated) {
    return (
      <div className="min-h-screen bg-slate-50 dark:bg-dark-900 flex items-center justify-center p-4">
        <div className="max-w-md w-full bg-white dark:bg-dark-800 rounded-2xl p-8 shadow-premium border border-slate-200 dark:border-dark-700">
          <div className="flex items-center justify-center mb-8">
            <div className="w-10 h-10 rounded-lg bg-brand-600 flex items-center justify-center text-white font-bold text-2xl mr-3 shadow-glow">F</div>
            <span className="text-2xl font-heading font-bold text-slate-800 dark:text-white tracking-tight">FinWise<span className="text-brand-500">ML</span></span>
          </div>

          <p className="text-center text-sm text-slate-600 dark:text-slate-300 mb-5">Bankaya başvurmadan önce kredi onay durumunuzu ve risk oranınızı öğrenin. Eğitim amaçlı bir uygulamadır.</p>

          <h1 className="text-center text-lg font-semibold text-slate-700 dark:text-slate-200 mb-6">
            {authView === 'login' ? 'Hesabınıza giriş yapın' : 'Yeni hesap oluşturun'}
          </h1>

          {authView === 'register' ? (
            <RegisterForm
              onAuthenticated={authLogin}
              onSwitchToLogin={() => { setAuthView('login'); setLoginError(""); }}
            />
          ) : (
          challenge ? (
          <form onSubmit={handleLogin} className="space-y-4" aria-label="İki adımlı doğrulama">
            <p className="text-sm text-slate-600 dark:text-slate-300">Şifreniz doğru. Telefonunuzdaki doğrulama uygulamasında (Google Authenticator gibi) FinWise için görünen <strong>6 haneli kodu</strong> yazın.</p>
            <div>
              <label htmlFor="login-code" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Doğrulama kodu</label>
              <input id="login-code" autoComplete="one-time-code" inputMode="text" autoFocus required value={code} onChange={(e) => setCode(e.target.value)} placeholder="123456" className="w-full px-4 py-2 rounded-xl bg-slate-50 dark:bg-dark-900 border border-slate-200 dark:border-dark-700 text-slate-900 dark:text-white text-lg tracking-widest focus:ring-2 focus:ring-brand-500 outline-none" />
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Telefonunuz yanınızda değilse kurtarma kodlarınızdan birini yazın; her kod bir kez çalışır.</p>
            </div>
            {loginError && <p role="alert" className="text-red-500 text-sm">{loginError}</p>}
            <button type="submit" disabled={isLoggingIn} className="w-full py-3 bg-brand-600 hover:bg-brand-700 text-white rounded-xl font-medium transition-all shadow-md flex justify-center items-center">
              {isLoggingIn ? <Loader2 className="animate-spin" /> : "Doğrula ve Giriş Yap"}
            </button>
            <button type="button" onClick={() => { setChallenge(""); setLoginError(""); }} className="w-full text-sm text-slate-500 dark:text-slate-400 hover:text-slate-700">Geri dön</button>
          </form>
          ) : (
          <form onSubmit={handleLogin} className="space-y-4">
            <div>
              <label htmlFor="login-username" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Kullanıcı Adı</label>
              <input id="login-username" autoComplete="username" type="text" value={username} onChange={e => setUsername(e.target.value)} required className="w-full px-4 py-2 rounded-xl bg-slate-50 dark:bg-dark-900 border border-slate-200 dark:border-dark-700 text-slate-900 dark:text-white focus:ring-2 focus:ring-brand-500 outline-none" />
            </div>
            <div>
              <label htmlFor="login-password" className="block text-sm font-medium text-slate-700 dark:text-slate-300 mb-1">Şifre</label>
              <input id="login-password" autoComplete="current-password" type="password" value={password} onChange={e => setPassword(e.target.value)} required className="w-full px-4 py-2 rounded-xl bg-slate-50 dark:bg-dark-900 border border-slate-200 dark:border-dark-700 text-slate-900 dark:text-white focus:ring-2 focus:ring-brand-500 outline-none" />
            </div>
            {loginError && <p className="text-red-500 text-sm">{loginError}</p>}
            <button type="submit" disabled={isLoggingIn} className="w-full py-3 bg-brand-600 hover:bg-brand-700 text-white rounded-xl font-medium transition-all shadow-md flex justify-center items-center">
              {isLoggingIn ? <Loader2 className="animate-spin" /> : "Giriş Yap"}
            </button>

            <p className="text-center text-sm text-slate-500 dark:text-slate-400">
              Hesabınız yok mu?{" "}
              <button
                id="switch-to-register"
                type="button"
                onClick={() => { setAuthView('register'); setLoginError(""); }}
                className="font-medium text-brand-600 hover:text-brand-700 dark:text-brand-400"
              >
                Hesap Oluştur
              </button>
            </p>
          </form>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-50 dark:bg-dark-900 transition-colors duration-300">
      {/* Top Navbar */}
      <header className="sticky top-0 z-30 h-16 bg-white/80 dark:bg-dark-800/80 backdrop-blur-md border-b border-slate-200 dark:border-dark-700 flex items-center justify-between px-6 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-brand-600 flex items-center justify-center text-white font-bold text-xl shadow-glow">F</div>
          <span className="text-xl font-heading font-bold text-slate-800 dark:text-white tracking-tight">FinWise<span className="text-brand-500">ML</span></span>
        </div>

        <nav aria-label="Ana menü" className="hidden md:flex items-center gap-1 text-sm font-medium">
          {tabs.map((tab) => <TabButton key={tab.id} label={tab.label} active={activeTab === tab.id} onClick={() => setActiveTab(tab.id)} />)}
        </nav>

        <div className="flex items-center gap-2">
          <button 
            onClick={() => { setShowHistory(true); loadHistory(); }}
            className="flex items-center gap-2 px-3 py-2 text-sm font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-dark-700 rounded-xl transition-colors"
          >
            <History size={18} /> <span className="sr-only sm:not-sr-only">Başvuru Geçmişi</span>
          </button>
          <button onClick={() => fetchData()} disabled={isRefreshing} className="hidden sm:block p-2 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-dark-700" title="Bilgileri yenile" aria-label="Bilgileri yenile">
            <RefreshCw size={18} className={isRefreshing ? "animate-spin" : ""} />
          </button>
          {mounted && (
            <button 
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              className="p-2 text-slate-400 hover:text-brand-500 transition-colors rounded-lg hover:bg-slate-100 dark:hover:bg-dark-700"
              title="Tema Değiştir"
              aria-label={theme === 'dark' ? 'Açık temaya geç' : 'Koyu temaya geç'}
            >
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
          )}
          <div className="flex items-center gap-3 pl-3 border-l border-slate-200 dark:border-dark-700">
            <div className="text-right hidden sm:block">
              <p className="text-sm font-medium text-slate-700 dark:text-slate-200">{authUsername || "Kullanıcı"}</p>
              {isAdmin && <p className="text-xs font-semibold text-brand-700 dark:text-brand-300">Yönetici</p>}
            </div>
            <button onClick={() => { setActiveTab("dashboard"); void signOut(); }} className="w-9 h-9 rounded-full bg-red-100 dark:bg-red-900/30 flex items-center justify-center text-red-600 font-bold border border-red-200 dark:border-red-800 hover:bg-red-200 transition-colors" title="Çıkış Yap" aria-label="Oturumu kapat">
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </header>

      <nav aria-label="Mobil menü" className="md:hidden sticky top-16 z-20 flex overflow-x-auto gap-1 px-3 py-2 text-sm font-medium bg-white dark:bg-dark-800 border-b border-slate-200 dark:border-dark-700 print:hidden">
        {tabs.map((tab) => <TabButton key={tab.id} label={tab.label} active={activeTab === tab.id} onClick={() => setActiveTab(tab.id)} />)}
      </nav>

      {/* Main Content */}
      <main className="mx-auto px-4 sm:px-6 lg:px-10 py-6 space-y-6">
        
        {healthStatus === "down" && (
          <p role="alert" className="px-4 py-3 rounded-xl bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300 text-sm">
            Sunucuya şu anda ulaşılamıyor. Biraz bekleyip sayfayı yenileyin.
          </p>
        )}

        {activeTab === 'dashboard' && (
          <>
            <div className={`grid grid-cols-2 gap-4 print:hidden ${isStaff ? "lg:grid-cols-4" : "lg:grid-cols-3"}`}>
              <StatCard title="Toplam başvuru" value={dashboardStats ? String(dashboardStats.total_applications) : "—"} hint={isAdmin ? "Tüm kullanıcıların" : "Sizin değerlendirdikleriniz"} icon={<CreditCard className="text-brand-600" size={20} />} />
              <StatCard title="Onay oranı" value={dashboardStats?.total_applications ? `%${dashboardStats.approval_rate}` : "—"} hint="Uygun bulunan başvuruların payı" icon={<TrendingUp className="text-emerald-600" size={20} />} />
              <StatCard title="Onaylanan tutar" value={dashboardStats?.total_volume ?? "—"} hint="Uygun bulunan kredilerin toplamı" icon={<Wallet className="text-brand-600" size={20} />} />
              {isStaff && <StatCard
                title="Gelir grupları arası eşitlik"
                value={typeof dashboardStats?.di_score === "number" ? formatPercent(dashboardStats.di_score) : "Veri az"}
                hint={typeof dashboardStats?.di_score === "number"
                  ? (dashboardStats.di_score >= 0.8 ? "İyi: %80 ve üzeri yeterli" : "Dikkat: en az %80 olmalı")
                  : "En az 100 başvuru gerekir"}
                icon={<ShieldCheck className="text-amber-600" size={20} />}
              />}
            </div>
            <ApplicationForm key={opened.count} initialData={opened.application} onEvaluated={fetchData} />
          </>
        )}
        {activeTab === 'mining' && isStaff && <DataMiningView />}
        {activeTab === 'model' && isStaff && <ModelAnalysisView />}
        {activeTab === 'admin' && isAdmin && <AdminView onChanged={fetchData} />}
        {activeTab === 'reports' && isStaff && <ReportsView />}
        {activeTab === 'settings' && <SettingsView />}

      </main>

      {/* History Drawer */}
      {showHistory && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="absolute inset-0 bg-slate-900/40 backdrop-blur-sm" onClick={() => setShowHistory(false)}></div>
          <div className="relative w-full max-w-lg bg-white dark:bg-dark-800 shadow-2xl border-l border-slate-200 dark:border-dark-700 flex flex-col animate-in slide-in-from-right duration-300">
            <div className="flex items-center justify-between p-5 border-b border-slate-200 dark:border-dark-700">
              <h3 className="text-lg font-bold text-slate-800 dark:text-white flex items-center gap-2">
                <History size={20} className="text-brand-500" /> Başvuru Geçmişi
              </h3>
              <button onClick={() => setShowHistory(false)} aria-label="Geçmişi kapat" className="p-1.5 rounded-lg hover:bg-slate-100 dark:hover:bg-dark-700 text-slate-400 hover:text-slate-600 dark:hover:text-white transition">
                <X size={20} />
              </button>
            </div>
            <div className="flex-1 overflow-auto p-5">
              {historyLoading ? (
                <div className="flex items-center justify-center py-12"><Loader2 className="animate-spin text-brand-500" size={32} /></div>
              ) : historyError ? (
                <p role="alert" className="py-12 text-center text-red-600 dark:text-red-400">{historyError}</p>
              ) : historyData.length === 0 ? (
                <div className="py-12 text-center text-slate-500 dark:text-slate-400">Henüz başvuru yok. İlk başvuruyu değerlendirdiğinizde burada görünür.</div>
              ) : (
                <div className="space-y-3">
                  {historyData.map((app) => (
                    <button 
                      type="button"
                      key={app.id} 
                      onClick={() => {
                        setOpened((o) => ({ application: app, count: o.count + 1 }));
                        setActiveTab('dashboard');
                        setShowHistory(false);
                      }}
                      className="w-full text-left flex items-center justify-between p-4 rounded-xl bg-slate-50 dark:bg-dark-900 border border-slate-100 dark:border-dark-700 hover:shadow-md hover:border-brand-300 dark:hover:border-brand-700 transition-all cursor-pointer"
                    >
                      <div className="flex items-center gap-3">
                        <div className={`w-9 h-9 rounded-full flex items-center justify-center text-xs font-bold ${
                          app.decision === 'Approved' ? 'bg-emerald-100 text-emerald-600 dark:bg-emerald-900/30' : 'bg-red-100 text-red-600 dark:bg-red-900/30'
                        }`}>
                          {app.decision === 'Approved' ? '✓' : '✕'}
                        </div>
                        <div>
                          <p className="text-sm font-medium text-slate-800 dark:text-white">
                            {app.applicant_name?.startsWith("Başvuru #") ? `Başvuru ${app.id}` : app.applicant_name || `Başvuru ${app.id}`}
                            <span className={`text-xs ml-2 px-2 py-0.5 rounded-full ${
                              app.decision === 'Approved' ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400' : 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400'
                            }`}>
                              {app.decision === 'Approved' ? 'Uygun' : 'Uygun değil'}
                            </span>
                          </p>
                          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{app.created_at ? `${new Date(`${app.created_at}Z`).toLocaleDateString('tr-TR')} · ` : ''}{formatMoney(app.loan_amnt ?? 0, asCurrency(app.currency))} · Risk {formatRisk(app.risk_score ?? 0)}</p>
                        </div>
                      </div>
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function TabButton({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      aria-current={active ? "page" : undefined}
      className={`whitespace-nowrap px-3 py-2 rounded-lg transition ${active ? "bg-brand-50 dark:bg-brand-900/30 text-brand-700 dark:text-brand-300 font-bold" : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-dark-700"}`}
    >
      {label}
    </button>
  );
}

function StatCard({ title, value, hint, icon }: { title: string; value: string; hint: string; icon: React.ReactNode }) {
  return (
    <div className="bg-white dark:bg-dark-800 rounded-2xl p-4 sm:p-5 shadow-sm border border-slate-200 dark:border-dark-700">
      <div className="flex items-center gap-2 text-sm font-medium text-slate-600 dark:text-slate-300">{icon} {title}</div>
      <p className="text-2xl font-heading font-bold text-slate-800 dark:text-white mt-2">{value}</p>
      <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{hint}</p>
    </div>
  );
}
