/**
 * FinWise ML Platform — Production API Client
 * 
 * Requires NEXT_PUBLIC_API_URL environment variable to be set.
 * Handles JWT authentication, 401 auto-logout, and structured error responses.
 */
import { AdminUser, ApplicationFormData, AuditEntry, BatchResult, CreditEvaluationResponse, CustomerRecord, FairnessReport, MiningReport, LoginResponse, RegisterRequest, RegisterResponse, DashboardStats, HistoryResponse } from "@/types";
import { useAuthStore } from "@/lib/store";
import { saveFile } from "@/lib/download";
import { valueLabel } from "@/lib/labels";

const API_URL = process.env.NEXT_PUBLIC_API_URL;

if (!API_URL) {
  console.warn(
    "[FinWise API] NEXT_PUBLIC_API_URL is not set. API calls will fail. " +
    "Set this in your .env.local file, e.g.: NEXT_PUBLIC_API_URL=http://localhost:5000"
  );
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

/**
 * Helper to fetch data from the Flask API.
 * Automatically attaches JWT token and handles 401 (unauthorized) responses.
 */
export async function fetchApi<T>(endpoint: string, options: RequestInit = {}): Promise<T> {
  if (!API_URL) {
    throw new ApiError("Uygulama ayarları eksik (sunucu adresi tanımlı değil).", 0);
  }

  const url = `${API_URL}${endpoint}`;
  
  const defaultHeaders: Record<string, string> = {
    "Content-Type": "application/json",
  };

  // Attach JWT token if available
  if (typeof window !== "undefined") {
    const token = localStorage.getItem("auth_token");
    if (token) {
      defaultHeaders["Authorization"] = `Bearer ${token}`;
    }
  }

  let response;
  try {
    response = await fetch(url, {
      ...options,
      headers: {
        ...defaultHeaders,
        ...options.headers,
      },
    });
  } catch {
    throw new ApiError("Sunucuya bağlanılamadı. İnternet bağlantınızı kontrol edip tekrar deneyin.", 503);
  }

  // 401 on an authenticated request: the session is no longer valid.
  // A 401 from the login endpoint means wrong credentials and is handled below.
  if (response.status === 401 && defaultHeaders["Authorization"] && endpoint !== "/auth/login") {
    useAuthStore.getState().logout();
    throw new ApiError("Oturum süresi doldu. Lütfen tekrar giriş yapın.", 401);
  }

  if (!response.ok) {
    if (response.status === 429 && !endpoint.startsWith("/auth/")) {
      throw new ApiError("Kısa sürede çok fazla işlem yapıldı. Lütfen biraz sonra tekrar deneyin.", 429);
    }
    if (response.status >= 500) {
      throw new ApiError("Sunucuda bir sorun oluştu. Lütfen biraz sonra tekrar deneyin.", response.status);
    }
    let errorMsg = "İşlem tamamlanamadı. Lütfen tekrar deneyin.";
    try {
      const errData = await response.json();
      errorMsg = errData.error || errData.message || errorMsg;
    } catch {
      // Response is not JSON
    }
    throw new ApiError(errorMsg, response.status);
  }

  return response.json();
}

/**
 * Check Backend Health
 */
export async function getHealth(): Promise<{ status: string; uptime_seconds: number }> {
  return fetchApi<{ status: string; uptime_seconds: number }>("/health");
}

/**
 * Get Applications History
 */
export async function getApplicationsHistory(limit = 20, needsReview = false): Promise<HistoryResponse> {
  return fetchApi<HistoryResponse>(`/api/v2/applications/history?limit=${limit}${needsReview ? "&needs_review=1" : ""}`);
}

/**
 * Evaluate Credit Risk (Example payload)
 */
export async function evaluateCredit(data: ApplicationFormData & { loan_grade: string }) {
  return fetchApi<CreditEvaluationResponse>('/degerlendir', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

/**
 * Başvuru verisini modelde yeniden çalıştırıp onay ihtimalini değiştiren senaryoları getirir.
 */
export async function getImprovementOptions(formData: ApplicationFormData) {
  return fetchApi<import("@/types").ImprovementOptionsResponse>("/api/v2/simulate/improvement-options", {
    method: "POST",
    body: JSON.stringify({ overrides: formData }),
  });
}

export async function getFraudStats() {
  return fetchApi<import("@/types").FraudStatistics>("/api/v2/offers/fraud-stats");
}

/** Asks about a stored decision; without an application id only general help is returned. */
export async function askAssistant(question: string, applicationId?: number): Promise<{ answer: string }> {
  return fetchApi<{ answer: string }>("/api/v2/ai-risk-assistant", {
    method: "POST",
    body: JSON.stringify({ question, application_id: applicationId }),
  });
}

/** Simulated TCKN lookup: returns a held-out record of the dataset. */
export async function fetchCustomerRecord(tckn: string): Promise<CustomerRecord> {
  return fetchApi<CustomerRecord>(`/customer/${tckn}`);
}

export async function getMiningReport(): Promise<MiningReport> {
  return fetchApi<MiningReport>("/api/v2/data-mining/report");
}

/** Downloads the PDF report of an application. */
export async function downloadApplicationPdf(applicationId: number): Promise<void> {
  const token = useAuthStore.getState().token;
  const res = await fetch(`${API_URL}/api/v2/applications/${applicationId}/report/pdf`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (res.status === 401) useAuthStore.getState().logout();
  if (!res.ok) throw new ApiError("Rapor indirilemedi. Lütfen tekrar deneyin.", res.status);
  saveFile(await res.blob(), `FinWise_Kredi_Raporu_${applicationId}.pdf`);
}

export async function getDashboardStats(): Promise<DashboardStats> {
  return fetchApi<DashboardStats>("/api/dashboard-stats");
}

export async function getFairnessReport(): Promise<FairnessReport> {
  return fetchApi<FairnessReport>("/fairness/daily");
}

/**
 * Login function
 */
export async function login(username: string, password: string): Promise<LoginResponse> {
  try {
    return await fetchApi<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      throw new ApiError("Kullanıcı adı veya şifre hatalı.", 401);
    }
    if (err instanceof ApiError && err.status === 429) {
      throw new ApiError("Çok fazla giriş denemesi. Lütfen daha sonra tekrar deneyin.", 429);
    }
    throw err;
  }
}

/** Backend /auth/register error messages -> Turkish UI labels */
const REGISTER_ERROR_TR: Record<string, string> = {
  "Public registration is disabled": "Yeni kayıtlar şu anda kapalı.",
  "username and password required": "Kullanıcı adı ve şifre zorunludur.",
  "valid email is required": "Geçerli bir e-posta adresi girin.",
  "password must be at least 10 chars and include upper/lowercase letters and digits":
    "Şifre en az 10 karakter olmalı; büyük harf, küçük harf ve rakam içermelidir.",
  "valid invite code is required": "Davet kodu geçersiz.",
  "email domain is not allowed": "Bu e-posta alan adıyla kayıt yapılamıyor.",
  "username already exists": "Bu kullanıcı adı zaten alınmış.",
  "email already exists": "Bu e-posta adresi zaten kayıtlı.",
  "privacy notice must be accepted": "Devam etmek için Aydınlatma Metni'ni okuduğunuzu onaylayın.",
  "invalid username": "Kullanıcı adı 3-30 karakter olmalı; yalnızca harf, rakam, nokta, tire ve alt çizgi içerebilir.",
};

function toTurkish(err: unknown): unknown {
  return err instanceof ApiError ? new ApiError(REGISTER_ERROR_TR[err.message] ?? err.message, err.status) : err;
}

/* --- Administration (the backend accepts these only from admins) --- */

export async function getUsers(): Promise<AdminUser[]> {
  return (await fetchApi<{ users: AdminUser[] }>("/auth/admin/users")).users;
}

export async function getAuditLog(): Promise<AuditEntry[]> {
  return (await fetchApi<{ entries: AuditEntry[] }>("/auth/admin/audit-log")).entries;
}

export async function createUser(data: { username: string; email: string; password: string; role: string }): Promise<void> {
  try {
    await fetchApi("/auth/admin/create-user", { method: "POST", body: JSON.stringify(data) });
  } catch (err) {
    throw toTurkish(err);
  }
}

export async function updateUser(id: number, changes: { role?: string; is_active?: boolean; new_password?: string; reset_two_factor?: boolean }): Promise<void> {
  await fetchApi(`/auth/admin/users/${id}`, { method: "PATCH", body: JSON.stringify(changes) });
}

export async function overrideDecision(applicationId: number, decision: "ONAYLANDI" | "REDDEDİLDİ", reason: string): Promise<void> {
  await fetchApi("/override", {
    method: "POST",
    body: JSON.stringify({ application_id: applicationId, new_decision: decision, reason }),
  });
}

/** Scores the rows of a CSV file, or the built-in sample; nothing is stored. */
export async function evaluateBatch(source: { csv: string } | { sample: true }): Promise<BatchResult> {
  return fetchApi<BatchResult>("/api/v2/batch-evaluate", { method: "POST", body: JSON.stringify(source) });
}

/**
 * Register a new user (self-signup always gets the 'analyst' role on the backend)
 */
export async function register(data: RegisterRequest): Promise<RegisterResponse> {
  try {
    return await fetchApi<RegisterResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(data),
    });
  } catch (err) {
    if (err instanceof ApiError) {
      if (err.status === 429) {
        throw new ApiError("Çok fazla kayıt denemesi. Lütfen daha sonra tekrar deneyin.", 429);
      }
      throw new ApiError(REGISTER_ERROR_TR[err.message] ?? err.message, err.status);
    }
    throw err;
  }
}

/**
 * Aktif oturumdaki kullanıcının profil bilgilerini getirir.
 */
/** Second login step: the 6-digit code from the authenticator app, or a recovery code. */
export async function loginTwoFactor(challenge: string, code: string): Promise<LoginResponse> {
  return fetchApi<LoginResponse>("/auth/login/2fa", { method: "POST", body: JSON.stringify({ challenge, code }) });
}

export async function startTwoFactor(password: string) {
  return fetchApi<import("@/types").TwoFactorSetup>("/auth/2fa/setup", { method: "POST", body: JSON.stringify({ password }) });
}

export async function enableTwoFactor(code: string): Promise<{ recovery_codes: string[] }> {
  return fetchApi<{ recovery_codes: string[] }>("/auth/2fa/enable", { method: "POST", body: JSON.stringify({ code }) });
}

export async function disableTwoFactor(password: string, code: string): Promise<void> {
  await fetchApi("/auth/2fa/disable", { method: "POST", body: JSON.stringify({ password, code }) });
}

export async function getSessions() {
  return fetchApi<{ sessions: import("@/types").LoginSession[] }>("/auth/sessions");
}

export async function closeSession(id: number): Promise<void> {
  await fetchApi(`/auth/sessions/${id}`, { method: "DELETE" });
}

export async function closeOtherSessions(): Promise<number> {
  return (await fetchApi<{ closed: number }>("/auth/sessions/close-others", { method: "POST", body: "{}" })).closed;
}

/** Ends the session on the server too, then forgets the token. */
export async function signOut(): Promise<void> {
  try {
    await fetchApi("/auth/logout", { method: "POST", body: "{}" });
  } catch {
    // Already invalid or offline: forgetting the token is still the right thing
  }
  useAuthStore.getState().logout();
}

export async function getUserProfile() {
  return fetchApi<import("@/types").UserProfile>("/auth/me");
}

/**
 * Kullanıcı şifresini günceller.
 */
export async function changePassword(old_password: string, new_password: string): Promise<{ message: string }> {
  const res = await fetchApi<{ message: string; access_token: string }>("/auth/change-password", {
    method: "POST",
    body: JSON.stringify({ old_password, new_password }),
  });
  // The old token is revoked by the backend
  useAuthStore.getState().setToken(res.access_token);
  return res;
}

/**
 * Kullanıcı profil bilgilerini (e-posta vb.) günceller.
 */
interface MyData {
  generated_at: string;
  account: { username: string; email: string; role: string; created_at: string | null; last_login: string | null; privacy_notice_version: string | null; privacy_notice_accepted_at: string | null };
  applications: {
    id: number; created_at: string | null; applicant_name: string | null; currency: string; person_age: number; person_income: number;
    person_emp_length: number; person_home_ownership: string; loan_amnt: number; loan_intent: string;
    cb_person_cred_hist_length: number; cb_person_default_on_file: string; decision: string; risk: number | null;
  }[];
}

const dateText = (value: string | null) => (value ? new Date(`${value.replace(/Z$/, "")}Z`).toLocaleString("tr-TR") : "Yok");

/**
 * KVKK: everything stored about the user, as a JSON file with Turkish headings so that it
 * can be read in any text editor and still be used by another program. Returns the file name.
 */
export async function downloadMyData(): Promise<string> {
  const data = await fetchApi<MyData>("/auth/my-data");
  const currency = (code: string) => (code === "TRY" ? "TL" : "$");
  const readable = {
    "Açıklama": "FinWise'da sizin hakkınızda saklanan bilgilerin tamamı (KVKK m. 11). Şifreniz geri çevrilemeyen bir özet olarak saklandığı için bu dosyada yoktur.",
    "Oluşturulma tarihi": dateText(data.generated_at),
    "Hesap": {
      "Kullanıcı adı": data.account.username,
      "E-posta": data.account.email,
      "Üyelik tarihi": dateText(data.account.created_at),
      "Son giriş": dateText(data.account.last_login),
      "Onaylanan aydınlatma metni": data.account.privacy_notice_version ?? "Yok",
      "Onay tarihi": dateText(data.account.privacy_notice_accepted_at),
    },
    [`Başvurular (${data.applications.length})`]: data.applications.map((a) => ({
      "Başvuru no": a.id,
      "Tarih": dateText(a.created_at),
      // An empty name is stored as an internal label such as "Başvuru #1a2b"
      "Ad soyad": !a.applicant_name || a.applicant_name.startsWith("Başvuru #") ? "Yazılmamış" : a.applicant_name,
      "Yaş": a.person_age,
      "Yıllık gelir": `${Math.round(a.person_income).toLocaleString("tr-TR")} ${currency(a.currency)}`,
      "Çalışma süresi (yıl)": a.person_emp_length,
      "Ev durumu": valueLabel(a.person_home_ownership),
      "İstenen kredi": `${Math.round(a.loan_amnt).toLocaleString("tr-TR")} ${currency(a.currency)}`,
      "Kredi amacı": valueLabel(a.loan_intent),
      "Kredi geçmişi (yıl)": a.cb_person_cred_hist_length,
      "Geçmişte ödenmemiş borç": a.cb_person_default_on_file === "Y" ? "Var" : "Yok",
      "Sonuç": a.decision === "ONAYLANDI" ? "Uygun" : "Uygun değil",
      "Geri ödenmeme riski": a.risk === null ? "Hesaplanmadı" : `%${Math.round(a.risk * 100)}`,
    })),
  };
  const filename = `finwise-verilerim-${new Date().toISOString().slice(0, 10)}.json`;
  saveFile(new Blob([JSON.stringify(readable, null, 2)], { type: "application/json" }), filename);
  return filename;
}

/** KVKK: deletes the account and its applications, then ends the session. */
export async function deleteAccount(password: string): Promise<void> {
  await fetchApi<{ message: string }>("/auth/account", { method: "DELETE", body: JSON.stringify({ password }) });
  useAuthStore.getState().logout();
}

/** Renames the account; the old token names the old user, so a new one replaces it. */
export async function changeUsername(new_username: string, password: string): Promise<{ message: string; username: string }> {
  const res = await fetchApi<{ message: string; username: string; access_token: string }>("/auth/change-username", {
    method: "POST",
    body: JSON.stringify({ new_username, password }),
  });
  const { role } = useAuthStore.getState();
  useAuthStore.getState().login(res.access_token, res.username, role ?? "analyst");
  return res;
}

export async function updateProfile(email: string, password: string): Promise<{ message: string; email: string }> {
  return fetchApi<{ message: string; email: string }>("/auth/update-profile", {
    method: "PUT",
    body: JSON.stringify({ email, password }),
  });
}

/** Instalments of a lira loan at the rates published by the banks. */
export async function getBankOffers(payload: { amount: string; term_months: number }) {
  return fetchApi<import("@/types").BankOffersResponse>("/api/v2/bank-offers", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

/**
 * Canlı popülasyon veri kayması ve PSI (Population Stability Index) analizini getirir.
 */
export async function getModelDrift(windowSize: number = 500) {
  return fetchApi<import("@/types").DriftAnalysisResponse>(`/api/v2/monitoring/drift?window=${windowSize}`);
}

/**
 * Popülasyon kayması hesaplamasını canlı veritabanı kayıtları üzerinden yeniden tetikler.
 */
export async function recalculateModelDrift() {
  return fetchApi<{ message: string; data: import("@/types").DriftAnalysisResponse }>("/api/v2/monitoring/drift/recalculate", {
    method: "POST",
  });
}


