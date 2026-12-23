/** With two-step verification the password step returns only a challenge. */
export interface LoginResponse {
  access_token?: string;
  token_type?: string;
  username?: string;
  role?: string;
  two_factor_required?: boolean;
  challenge?: string;
}

export interface LoginSession {
  id: number;
  current: boolean;
  device: string;
  ip: string | null;
  created_at: string;
  last_seen_at: string;
}

export interface TwoFactorSetup {
  secret: string;
  uri: string;
  qr: string;
}

export interface RegisterRequest {
  username: string;
  email: string;
  password: string;
  invite_code?: string;
  privacy_notice_accepted: boolean;
}

export interface RegisterResponse {
  message: string;
  username: string;
}

export interface DashboardStats {
  total_applications: number;
  approval_rate: number | string;
  total_volume: string;
  di_score: number | null;
  application_trend?: string;
  approval_trend?: string;
  volume_trend?: string;
  di_trend?: string;
}

export interface ShapFeature {
  feature: string;
  contribution: number;
}

/** Form inputs are kept as text until they are validated. */
export type ApplicationFormData = Record<
  | "currency"
  | "applicant_name"
  | "person_age"
  | "person_income"
  | "person_emp_length"
  | "person_home_ownership"
  | "loan_amnt"
  | "loan_int_rate"
  | "loan_intent"
  | "cb_person_cred_hist_length"
  | "cb_person_default_on_file",
  string
>;

export interface ImprovementSuggestion {
  code: string;
  title: string;
  approval_probability_delta: number;
  simulated: { tahmin: string; onay_olasiligi: number };
}

/** One change that would turn a refusal into an approval; amounts are in the entered currency. */
export interface ApprovalPath {
  code: string;
  loan_amnt?: number;
  person_income?: number;
  risk: number;
}

export interface ImprovementOptionsResponse {
  suggestions: ImprovementSuggestion[];
  approval_paths: ApprovalPath[];
}

export interface FraudStatistics {
  total_applications: number;
  blocked: number;
  blocked_rate: number;
  rules: { code: string; title: string; count: number }[];
  recent: { application_id: number; created_at: string; reasons: string[] }[];
}

export interface PaymentBurden {
  term: number;
  bank_name: string;
  monthly_rate: number;
  instalment: number;
  monthly_income: number;
  share: number;
  level: "ok" | "watch" | "high";
}

export interface FraudAnalysis {
  is_fraud: boolean;
  score: number;
  reasons: string[];
}

export interface CreditEvaluationResponse {
  application_id: number;
  decision: "Approved" | "Rejected";
  onay_olasiligi: number;
  red_olasiligi: number;
  threshold: number;
  borderline?: boolean;
  summary: string;
  reasons: { text: string; effect: "olumlu" | "olumsuz" }[];
  shap_top_features?: ShapFeature[];
  explanation_method?: "shap" | "heuristic";
  adverse_action?: { recommendations: string[] };
  fraud_analysis?: FraudAnalysis;
  /** Lira loans only: instalment at the lowest published rate against the monthly income */
  payment_burden?: PaymentBurden;
}

export interface Application {
  id: number;
  applicant_name?: string;
  decision: string;
  risk_score?: number;
  model_used?: string;
  /** In the currency the applicant used. */
  loan_amnt?: number;
  currency?: string;
  created_at?: string | null;
  is_overridden?: boolean;
  needs_review?: boolean;
  evaluated_by?: string | null;
  form_data?: Record<string, string | number | null>;
}

/** A dataset record returned by the simulated TCKN lookup. */
export interface CustomerRecord {
  record_no: number;
  defaulted: boolean;
  profile: Record<string, string | number>;
}

interface GroupRate {
  group: string;
  default_rate: number;
  count: number;
}

/** Result of one approval limit on the test records. */
export interface LimitOutcome {
  limit: number;
  approved: number;
  missed: number;
  good_rejected: number;
  paid_amount: number;
  lost_amount: number;
}

export interface BatchResult {
  evaluated: number;
  skipped: number;
  errors: { line: number; error: string }[];
  threshold: number;
  approved: number;
  rejected: number;
  average_risk: number;
  approved_amount: number;
  accuracy: number | null;
  bands: { band: string; count: number; actual: number | null }[];
  items: { line: number; age: number; income: number; amount: number; risk: number; approved: boolean; defaulted: boolean | null }[];
}

/** Mean and standard deviation over the folds */
export interface CrossValidationScores {
  name: string;
  roc_auc_mean: number; roc_auc_std: number; f1_mean: number; f1_std: number;
  accuracy_mean: number; accuracy_std: number; recall_mean: number; recall_std: number;
}

export interface MiningReport {
  generated_at: string;
  model_version: string;
  dataset: { rows: number; columns: number; default_rate: number; missing: Record<string, number>; duplicates: number };
  preparation: {
    outliers_removed: number; rows_after_cleaning: number; dropped_columns: string[]; derived_columns: string[];
    train: number; validation: number; test: number;
  };
  patterns: Record<"loan_ratio" | "income" | "home" | "intent" | "past_default", GroupRate[]>;
  rules: { conditions: string[]; default_rate: number; count: number }[];
  segments: {
    k: number; silhouette: number;
    items: { count: number; age: number; income: number; employment: number; amount: number; ratio: number; default_rate: number }[];
  };
  associations: {
    min_support: number; min_confidence: number; max_len: number; base_rate: number; found: number;
    items: { items: string[]; support: number; confidence: number; lift: number; count: number }[];
  };
  comparison: { name: string; in_use: boolean; accuracy: number; precision: number; recall: number; f1: number; roc_auc: number; income_equality: number }[];
  cross_validation: {
    folds: number; records: number;
    items: (CrossValidationScores & { in_use: boolean })[];
    baseline: { name: string; accuracy_mean: number; accuracy_std: number; roc_auc_mean: number; f1_mean: number; recall_mean: number };
  };
  threshold: number;
  limits: LimitOutcome[];
  evaluation: {
    calibration: { band: string; count: number; predicted: number; actual: number }[];
    confusion: { tn: number; fp: number; fn: number; tp: number };
    roc: { fpr: number; tpr: number }[];
    importance: { feature: string; importance: number }[];
  };
}

export interface AdminUser {
  id: number;
  username: string;
  email: string;
  role: string;
  is_active: boolean;
  last_login: string | null;
  application_count: number;
  two_factor_enabled?: boolean;
}

export interface AuditEntry {
  id: number;
  event_type: string;
  username: string | null;
  application_id: number | null;
  created_at: string | null;
}

export interface HistoryResponse {
  applications: Application[];
}

export interface FairnessReport {
  date: string;
  status: "ok" | "insufficient_data";
  sample_size: number;
  min_sample_size: number;
  approval_rates: Record<string, number>;
  disparate_impact_ratio: number | null;
  passes_80_rule: boolean | null;
}

export interface UserProfile {
  id: number;
  username: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string | null;
  last_login: string | null;
  evaluated_count: number;
  two_factor_enabled?: boolean;
  recovery_codes_left?: number;
  previous_login: string | null;
  failed_logins_since_previous: number;
  recent_logins: { at: string; success: boolean; ip: string | null }[];
}

/** Amounts are lira. */
export interface BankOffer {
  bank_id: string;
  bank_name: string;
  url: string;
  condition: string;
  monthly_interest_rate: number;
  monthly_installment: number;
  processing_fee: number;
  total_repayment: number;
  annual_cost_rate: number;
}

export interface BankOffersResponse {
  checked_at: string;
  stale: boolean;
  offers: BankOffer[];
  other_banks: { bank_id: string; bank_name: string; url: string }[];
}

export interface FeatureDriftMetric {
  type: "numeric" | "categorical";
  psi: number;
  ks_statistic?: number;
  ks_pvalue?: number;
  drift_detected: boolean;
  status: "NORMAL" | "WARNING" | "CRITICAL";
  baseline_mean?: number;
  current_mean?: number;
  top_baseline_category?: string;
  top_current_category?: string;
}

export interface DriftAnalysisResponse {
  overall_status: "STABLE" | "MODERATE_DRIFT" | "CRITICAL_DRIFT" | "INSUFFICIENT_DATA";
  overall_psi: number;
  max_feature_psi: number;
  severity: "success" | "warning" | "danger" | "info";
  drifted_features_count: number;
  total_evaluated_features: number;
  total_live_applications_in_db: number;
  evaluation_window_size: number;
  sample_warning?: boolean;
  sample_warning_message?: string | null;
  summary_message: string;
  recommendations: string[];
  features: Record<string, FeatureDriftMetric>;
  threshold_benchmarks: {
    stable: string;
    moderate: string;
    critical: string;
  };
}
