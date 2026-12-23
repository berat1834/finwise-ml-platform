#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
FinWise Credit Risk API v2 - Secure Production Server
JWT authentication, rate limiting, model routing (single/shadow/canary),
Prometheus metrics, fairness monitoring, and AI assistant endpoints.
"""

import json
import logging
import os
import pickle
import re
import time
import uuid
from collections import Counter as Counter_, defaultdict
from datetime import datetime, timedelta, timezone
from functools import lru_cache, wraps
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import Lock
from typing import Any, cast

import bleach
import joblib
from dotenv import load_dotenv
from flask import Flask, jsonify, request, Response
from flasgger import Swagger
from flask_cors import CORS
from flask_jwt_extended import (
    JWTManager,
    create_access_token,
    get_jwt_identity,
    jwt_required,
)
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from sqlalchemy import inspect as sa_inspect
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()


def utcnow() -> datetime:
    """Return UTC now as naive datetime for DB compatibility."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _parse_bool(name: str, default: bool = False) -> bool:
    raw = str(os.getenv(name, str(default))).strip().lower()
    return raw in {"1", "true", "yes", "y", "on"}


def _split_csv_env(name: str, fallback: str) -> list[str]:
    raw = os.getenv(name, fallback)
    return [x.strip() for x in str(raw).split(",") if x.strip()]


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()
LOG_FILE = os.getenv("LOG_FILE", "logs/app.log")

Path("logs").mkdir(exist_ok=True)

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

file_handler = RotatingFileHandler(
    LOG_FILE,
    maxBytes=int(os.getenv("LOG_MAX_BYTES", 2097152)),
    backupCount=int(os.getenv("LOG_BACKUP_COUNT", 3)),
)
file_handler.setFormatter(
    logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
)
logging.getLogger().addHandler(file_handler)

# ---------------------------------------------------------------------------
# Flask app & extensions
# ---------------------------------------------------------------------------
app = Flask(__name__, static_folder=None)

# Number of reverse proxies in front of the app. Must stay 0 when clients connect
# directly, otherwise they could spoof their address via X-Forwarded-For.
_TRUSTED_PROXY_COUNT = int(os.getenv("TRUSTED_PROXY_COUNT", "0") or 0)
if _TRUSTED_PROXY_COUNT > 0:
    from werkzeug.middleware.proxy_fix import ProxyFix

    app.wsgi_app = ProxyFix(
        app.wsgi_app, x_for=_TRUSTED_PROXY_COUNT, x_proto=_TRUSTED_PROXY_COUNT
    )

from flask import Blueprint

auth_bp = Blueprint("auth", __name__)
credit_bp = Blueprint("credit", __name__)
dashboard_bp = Blueprint("dashboard", __name__)
compliance_bp = Blueprint("compliance", __name__)
health_bp = Blueprint("health", __name__)

APP_START_TS = time.time()
APP_ENV = os.getenv("FLASK_ENV", "production").lower()
IS_PRODUCTION = APP_ENV == "production"
SECURITY_HEADERS_ENABLED = _parse_bool("SECURITY_HEADERS_ENABLED", True)
ENFORCE_JSON_REQUESTS = _parse_bool("ENFORCE_JSON_REQUESTS", True)


_MIN_SECRET_LENGTH = 32
_PLACEHOLDER_SECRET_MARKERS = (
    "change-me",
    "changeme",
    "change_me",
    "change-in-production",
    "your-secret",
    "your-jwt",
    "your_secure",
    "dev-secret",
    "dev-jwt",
    "replace_me",
)


def validate_config() -> None:
    """Refuse to start with missing, short or publicly known signing keys."""
    for name in ("JWT_SECRET_KEY", "SECRET_KEY"):
        value = os.getenv(name, "").strip()
        lowered = value.lower()
        if len(value) < _MIN_SECRET_LENGTH or any(
            m in lowered for m in _PLACEHOLDER_SECRET_MARKERS
        ):
            raise RuntimeError(
                f"Refusing to start: {name} must be a random value of at least "
                f"{_MIN_SECRET_LENGTH} characters. Generate one with: "
                'python -c "import secrets; print(secrets.token_hex(32))"'
            )

    if IS_PRODUCTION and not os.getenv("DATABASE_URL"):
        raise RuntimeError("Refusing to start: DATABASE_URL must be set.")


CORS(
    cast(Any, app),
    origins=_split_csv_env(
        "ALLOWED_ORIGINS",
        "http://localhost:5000,http://127.0.0.1:5000,http://localhost:5500,http://127.0.0.1:5500,http://localhost:3000,http://localhost:3001",
    ),
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With", "X-Request-ID"],
    expose_headers=["X-Request-ID"],
    supports_credentials=True,
)


limiter = Limiter(
    get_remote_address,
    storage_uri=os.getenv("RATE_LIMIT_STORAGE_URL", "memory://"),
    default_limits=["200 per day", "50 per hour"],
)

# ---------------------------------------------------------------------------
# Database setup  (SQLAlchemy – models.py)
# ---------------------------------------------------------------------------
from app.models.models import (
    db,
    User,
    Application,
    ManualOverride,
    AuditLog,
    CustomerAppeal,
    UserSession,
)


# ---------------------------------------------------------------------------
# ML Model loading  (primary + optional canary)
# ---------------------------------------------------------------------------
from app.utils.data_utils import CATEGORICAL_COLS, NUMERIC_COLS
from app.ml.inference import predict_rejection_proba
from app.services.approval_paths import find_approval_paths
from app.services.plain_language import (
    BORDER_WIDTH,
    FRAUD_FILTER_VERSION,
    FRAUD_SUMMARY,
    answer_question,
    decision_summary,
    describe_factors,
    is_borderline,
    source_field,
)
from app.ml.model_constants import (
    PRODUCTION_MODEL_PATH,
    PRODUCTION_META_PATH,
    PRODUCTION_THRESHOLD_PATH,
)

_shap = None
SHAP_AVAILABLE = None  # None = not loaded yet


def _ensure_shap_loaded() -> bool:
    global _shap, SHAP_AVAILABLE
    if SHAP_AVAILABLE is not None:
        return SHAP_AVAILABLE
    try:
        import shap as _shap_module

        _shap = _shap_module
        SHAP_AVAILABLE = True
        logger.info("SHAP loaded on demand")
    except Exception as exc:
        SHAP_AVAILABLE = False
        logger.warning("SHAP not available – explanations disabled: %s", exc)
    return SHAP_AVAILABLE


def _load_model_safe(path: str):
    p = Path(path)
    if p.exists():
        m = joblib.load(p)
        logger.info("Loaded model: %s", path)
        return m
    logger.warning("Model file not found: %s", path)
    return None


def _load_meta_safe(path: str) -> dict:
    p = Path(path)
    if p.exists():
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return {"threshold": 0.5, "version": "unknown"}


def _load_threshold_safe(path: str, default: float = 0.5) -> float:
    p = Path(path)
    if p.exists():
        try:
            with open(p, "rb") as f:
                cfg = pickle.load(f)  # nosec B301 - our own local training artifact
            if isinstance(cfg, dict):
                return float(cfg.get("threshold", default))
            return float(cfg)
        except Exception:
            pass
    return default


PRIMARY_MODEL = _load_model_safe(PRODUCTION_MODEL_PATH)
PRIMARY_META = _load_meta_safe(PRODUCTION_META_PATH)
PRIMARY_THRESHOLD = _load_threshold_safe(
    PRODUCTION_THRESHOLD_PATH,
    float(PRIMARY_META.get("threshold", 0.5)),
)

CANARY_MODEL_PATH = os.getenv(
    "CANARY_MODEL_PATH",
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "model_production_fair.joblib"
    ),
)
CANARY_META_PATH = os.getenv(
    "CANARY_MODEL_META_PATH",
    os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "model_production_fair_meta.json"
    ),
)
CANARY_MODEL = _load_model_safe(CANARY_MODEL_PATH)
CANARY_META = _load_meta_safe(CANARY_META_PATH)
CANARY_THRESHOLD = float(CANARY_META.get("threshold", PRIMARY_THRESHOLD))

# ---------------------------------------------------------------------------
# Model Router
# ---------------------------------------------------------------------------
import hashlib as _hashlib


class ModelRouter:
    """Route prediction requests between primary and canary models."""

    MODES = ("single", "shadow", "canary")

    def __init__(self):
        self.mode = os.getenv("MODEL_ROUTING_MODE", "single").lower()
        if self.mode not in self.MODES:
            self.mode = "single"
        self.canary_percent = int(os.getenv("CANARY_PERCENT", "10"))
        self._counters = {"primary": 0, "canary": 0, "shadow_primary": 0}

    def _use_canary(self, route_key: str) -> bool:
        """Deterministic bucket assignment using route_key hash."""
        bucket = (
            int(_hashlib.md5(route_key.encode(), usedforsecurity=False).hexdigest(), 16)
            % 100
        )
        return bucket < self.canary_percent

    def route(self, feature_df, route_key: str = "") -> dict:
        """Return prediction dict with routing metadata."""
        if not route_key:
            route_key = str(uuid.uuid4())

        if self.mode == "single" or CANARY_MODEL is None:
            result = self._predict(
                PRIMARY_MODEL, PRIMARY_META, PRIMARY_THRESHOLD, feature_df
            )
            result["model_routing"] = {"mode": self.mode, "model_used": "primary"}
            self._counters["primary"] += 1
            return result

        if self.mode == "shadow":
            result = self._predict(
                PRIMARY_MODEL, PRIMARY_META, PRIMARY_THRESHOLD, feature_df
            )
            # Run canary silently
            try:
                self._predict(CANARY_MODEL, CANARY_META, CANARY_THRESHOLD, feature_df)
            except Exception:
                pass
            result["model_routing"] = {"mode": "shadow", "model_used": "primary"}
            self._counters["shadow_primary"] += 1
            return result

        # canary mode
        if self._use_canary(route_key):
            result = self._predict(
                CANARY_MODEL, CANARY_META, CANARY_THRESHOLD, feature_df
            )
            result["model_routing"] = {"mode": "canary", "model_used": "canary"}
            self._counters["canary"] += 1
        else:
            result = self._predict(
                PRIMARY_MODEL, PRIMARY_META, PRIMARY_THRESHOLD, feature_df
            )
            result["model_routing"] = {"mode": "canary", "model_used": "primary"}
            self._counters["primary"] += 1
        return result

    @staticmethod
    def _predict(model, meta: dict, threshold: float, df) -> dict:
        from app.utils.data_utils import remove_leakage_columns

        # Remove leakage columns first!
        df = remove_leakage_columns(df)
        model_input = df

        is_pipeline = hasattr(model, "named_steps")

        if not is_pipeline and hasattr(model, "feature_names_in_"):
            # Only apply get_dummies if it's not a pipeline (e.g. plain canary model)
            expected = list(getattr(model, "feature_names_in_"))
            current = list(df.columns)
            if set(expected) != set(current):
                encoded = pd.get_dummies(df)
                encoded = encoded.reindex(columns=expected, fill_value=0)
                model_input = encoded

        # Business convention in this project: class 1 = reject risk, class 0 = approve.
        rejection_prob = float(predict_rejection_proba(model, model_input)[0])
        approval_prob = 1.0 - rejection_prob
        decision = "REDDEDİLDİ" if rejection_prob >= threshold else "ONAYLANDI"
        return {
            "tahmin": decision,
            "onay_olasiligi": approval_prob,
            "red_olasiligi": rejection_prob,
            "threshold": threshold,
            "model_version": meta.get("version", "unknown"),
        }


router = ModelRouter()

# ---------------------------------------------------------------------------
# Auth hardening
# ---------------------------------------------------------------------------
_AUTH_WINDOW_SEC = int(os.getenv("AUTH_FAILURE_WINDOW_SEC", "900") or 900)
_AUTH_MAX_FAILURES = int(os.getenv("AUTH_MAX_FAILURES", "5") or 5)
_AUTH_BLOCK_SEC = int(os.getenv("AUTH_BLOCK_SECONDS", "600") or 600)
_auth_failures = defaultdict(list)
_auth_lock = Lock()


def _auth_key(username: str) -> str:
    return f"{username}|{request.remote_addr or ''}"


def _prune_failures(failures: list[int], now_ts: int) -> list[int]:
    return [ts for ts in failures if now_ts - ts <= _AUTH_WINDOW_SEC]


def _is_auth_temporarily_blocked(username: str) -> tuple[bool, int]:
    key = _auth_key(username)
    now_ts = int(time.time())
    with _auth_lock:
        failures = _prune_failures(_auth_failures.get(key, []), now_ts)
        _auth_failures[key] = failures
        if len(failures) < _AUTH_MAX_FAILURES:
            return False, 0
        oldest_recent = failures[-_AUTH_MAX_FAILURES]
        retry_after = _AUTH_BLOCK_SEC - (now_ts - oldest_recent)
        if retry_after > 0:
            return True, retry_after
        return False, 0


def _register_auth_failure(username: str) -> None:
    key = _auth_key(username)
    now_ts = int(time.time())
    with _auth_lock:
        failures = _prune_failures(_auth_failures.get(key, []), now_ts)
        failures.append(now_ts)
        _auth_failures[key] = failures


def _clear_auth_failures(username: str) -> None:
    with _auth_lock:
        _auth_failures.pop(_auth_key(username), None)


def _is_strong_password(password: str) -> bool:
    if len(password) < 10:
        return False
    if re.search(r"[A-Z]", password) is None:
        return False
    if re.search(r"[a-z]", password) is None:
        return False
    if re.search(r"\d", password) is None:
        return False
    return True


def _is_valid_email(email: str) -> bool:
    return re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", str(email or "")) is not None


def _registration_mode() -> str:
    mode = str(os.getenv("REGISTRATION_MODE", "closed")).strip().lower()
    if mode in {"closed", "invite_only", "domain_restricted", "public"}:
        return mode
    # Backward-compatible fallback for existing env flag.
    return "public" if _parse_bool("ALLOW_PUBLIC_REGISTRATION", False) else "closed"


def _allowed_registration_domains() -> set[str]:
    raw = str(os.getenv("REGISTRATION_ALLOWED_EMAIL_DOMAINS", "")).strip()
    if not raw:
        return set()
    return {d.strip().lower() for d in raw.split(",") if d.strip()}


def _email_domain(email: str) -> str:
    return str(email).split("@", 1)[-1].lower() if "@" in str(email) else ""


def _resolve_user(identity: str):
    if not identity:
        return None
    return User.query.filter_by(username=identity, is_active=True).first()


def _visible_applications(user):
    """Applications the user may read: everything for managers/admins, otherwise own ones."""
    if user is None:
        return Application.query.filter(db.false())
    if str(user.role).lower() in {"admin", "manager"}:
        return Application.query
    return Application.query.filter_by(analyst_id=user.id)


def _needs_review(record) -> bool:
    """Close to the limit and not yet looked at by a person."""
    return (
        record.reviewed_by_user_id is None
        and record.model_version != FRAUD_FILTER_VERSION
        and is_borderline(record.rejection_probability, record.threshold_used)
    )


def _needs_review_filter():
    """The same rule as ``_needs_review`` for database queries."""
    return db.and_(
        Application.reviewed_by_user_id.is_(None),
        db.func.coalesce(Application.model_version, "") != FRAUD_FILTER_VERSION,
        db.func.abs(Application.rejection_probability - Application.threshold_used)
        <= BORDER_WIDTH,
    )


def _plain_decision(record) -> dict:
    """Jargon-free view of a stored decision."""
    approved = (record.final_decision or record.decision) == "ONAYLANDI"
    if record.model_version == FRAUD_FILTER_VERSION:
        summary = FRAUD_SUMMARY
        factors = [
            {"text": reason, "effect": "olumsuz"}
            for reason in record.adverse_action_reasons or []
        ]
    else:
        summary = decision_summary(
            record.decision == "ONAYLANDI",
            record.rejection_probability,
            record.threshold_used,
        )
        factors = describe_factors(record.to_dict(), record.shap_values)
    if record.is_overridden:
        summary += " Bu karar daha sonra bir yetkili tarafından elle değiştirildi."
    return {"approved": approved, "summary": summary, "factors": factors}


def _credential_fingerprint(user) -> str:
    """Changes whenever the password changes, which invalidates older tokens."""
    return _hashlib.sha256(user.password_hash.encode()).hexdigest()[:16]


def _issue_token(user, session_id=None) -> str:
    """A token tied to a login session; ``session_id`` renews the current one."""
    now = utcnow()
    session = db.session.get(UserSession, session_id) if session_id else None
    if session is None or session.user_id != user.id or session.revoked_at:
        session = UserSession(
            user_id=user.id,
            created_at=now,
            ip_address=request.remote_addr,
            user_agent=(request.user_agent.string or "")[:255] or None,
        )
        db.session.add(session)
    session.last_seen_at = now
    session.expires_at = now + app.config["JWT_ACCESS_TOKEN_EXPIRES"]
    db.session.commit()
    return create_access_token(
        identity=user.username,
        additional_claims={
            "role": user.role,
            "user_id": user.id,
            "cred": _credential_fingerprint(user),
            "sid": session.id,
        },
    )


def _is_token_revoked(_jwt_header, jwt_payload) -> bool:
    """Reject tokens of deactivated/deleted users, tokens issued before a password change
    and tokens whose login session was closed."""
    user = _resolve_user(jwt_payload.get("sub"))
    if user is None or jwt_payload.get("cred") != _credential_fingerprint(user):
        return True
    session = db.session.get(UserSession, jwt_payload.get("sid") or 0)
    if session is None or session.user_id != user.id or session.revoked_at:
        return True
    now = utcnow()
    if (
        session.last_seen_at is None
        or (now - session.last_seen_at).total_seconds() > 60
    ):
        session.last_seen_at = now
        db.session.commit()
    return False


def _current_session_id():
    from flask_jwt_extended import get_jwt

    return get_jwt().get("sid")


def _close_sessions(user_id: int, keep=None) -> int:
    """Closes the user's open sessions, except ``keep``; returns how many were closed."""
    query = UserSession.query.filter(
        UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
    )
    if keep:
        query = query.filter(UserSession.id != keep)
    return query.update({"revoked_at": utcnow()}, synchronize_session=False)


def _current_di_ratio():
    """Latest audited DI ratio, else one computed from live decisions, else None."""
    from app.models.models import FairnessAudit
    from app.services.fairness_service import FairnessService

    audit = FairnessAudit.query.order_by(FairnessAudit.audit_date.desc()).first()
    ratio = audit.di_ratio if audit and audit.di_ratio is not None else None
    if ratio is None:
        ratio = FairnessService.summarize_applications()["di_ratio"]
    return round(ratio, 2) if ratio is not None else None


def _write_audit_event(
    *,
    event_type: str,
    identity: str = "",
    application_id=None,
    detail=None,
    status_code: int = 200,
    response_time_ms: float = 0.0,
) -> None:
    """Best-effort audit write helper; never raises to caller."""
    try:
        actor = _resolve_user(identity) if identity else None
        row = AuditLog(
            user_id=actor.id if actor else None,
            event_type=event_type,
            event_detail=json.dumps(detail or {}, ensure_ascii=False),
            application_id=(
                int(str(application_id))
                if application_id is not None and str(application_id).isdigit()
                else None
            ),
            endpoint=request.path,
            method=request.method,
            ip_address=request.remote_addr,
            user_agent=request.user_agent.string[:255] if request.user_agent else None,
            status_code=status_code,
            response_time_ms=float(response_time_ms or 0.0),
        )
        db.session.add(row)
        db.session.commit()
    except Exception as exc:
        db.session.rollback()
        logger.warning("Audit write skipped (%s): %s", event_type, exc)


def require_roles(*roles):
    allowed = {str(r).lower() for r in roles if r}

    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            identity = get_jwt_identity()
            actor = _resolve_user(identity)
            actor_role = str(actor.role if actor else "").lower()
            if actor_role not in allowed:
                return jsonify({"error": "Insufficient permissions"}), 403
            return fn(*args, **kwargs)

        return wrapper

    return decorator


# ---------------------------------------------------------------------------
# Prometheus metrics (optional – fail gracefully)
# ---------------------------------------------------------------------------
try:
    from prometheus_client import (
        CollectorRegistry,
        Counter,
        Gauge,
        Histogram,
        generate_latest,
        CONTENT_TYPE_LATEST,
    )

    _prom_registry = CollectorRegistry()
    _prom_requests = Counter(
        "finwise_requests_total",
        "Total API requests",
        ["endpoint"],
        registry=_prom_registry,
    )
    _prom_latency = Histogram(
        "finwise_request_latency_seconds",
        "Request latency",
        ["endpoint"],
        registry=_prom_registry,
    )
    _prom_rejection_rate = Gauge(
        "finwise_rejection_rate",
        "Rolling rejection rate",
        registry=_prom_registry,
    )
    _prom_approval_rate_protected = Gauge(
        "finwise_approval_rate_protected",
        "Approval rate for protected income group (Q1)",
        registry=_prom_registry,
    )
    _prom_approval_rate_reference = Gauge(
        "finwise_approval_rate_reference",
        "Approval rate for reference income group (Q5)",
        registry=_prom_registry,
    )
    _prom_di_ratio = Gauge(
        "finwise_fairness_di_ratio",
        "Disparate Impact ratio Q1/Q5",
        registry=_prom_registry,
    )
    _prom_daily_apps = Counter(
        "finwise_daily_applications_total",
        "Daily credit applications",
        registry=_prom_registry,
    )
    _prom_routing_mode = Gauge(
        "finwise_model_routing_mode",
        "Model routing mode indicator",
        ["mode"],
        registry=_prom_registry,
    )
    _prom_canary_loaded = Gauge(
        "finwise_canary_model_loaded",
        "Whether canary model is loaded",
        registry=_prom_registry,
    )
    _prom_canary_percent = Gauge(
        "finwise_canary_percent",
        "Configured canary traffic percentage",
        registry=_prom_registry,
    )
    _prom_canary_loaded.set(1 if CANARY_MODEL is not None else 0)
    _prom_canary_percent.set(router.canary_percent)
    for mode in ModelRouter.MODES:
        _prom_routing_mode.labels(mode=mode).set(1 if mode == router.mode else 0)

    # Adapter telemetry gauges (values updated dynamically in /metrics)
    _prom_adapter_attempts = Gauge(
        "finwise_adapter_attempts_total",
        "Total offer adapter attempts per bank",
        ["bank_code"],
        registry=_prom_registry,
    )
    _prom_adapter_success = Gauge(
        "finwise_adapter_success_total",
        "Successful offer adapter calls per bank",
        ["bank_code"],
        registry=_prom_registry,
    )
    _prom_adapter_fail = Gauge(
        "finwise_adapter_fail_total",
        "Failed offer adapter calls per bank",
        ["bank_code"],
        registry=_prom_registry,
    )
    _prom_adapter_fallback = Gauge(
        "finwise_adapter_fallback_total",
        "Total mock fallback activations",
        registry=_prom_registry,
    )

    PROM_AVAILABLE = True
    logger.info("Prometheus metrics initialised")
except Exception as _prom_err:
    PROM_AVAILABLE = False
    generate_latest = None
    CONTENT_TYPE_LATEST = "text/plain"
    logger.warning("Prometheus not available: %s", _prom_err)

# ---------------------------------------------------------------------------
# In-memory application stats
# ---------------------------------------------------------------------------
_stats = {"total": 0, "approved": 0, "rejected": 0, "overridden": 0}

# ---------------------------------------------------------------------------
# Feature helpers
# ---------------------------------------------------------------------------
import pandas as pd

# The model was trained on dollar amounts, so amounts are stored in dollars. The currency
# the applicant used and its rate are stored too, see app/services/currency.py.
from app.services.currency import entered_amount, find_currency, format_totals

FEATURE_COLS = NUMERIC_COLS + CATEGORICAL_COLS  # from data_utils


def _loan_to_income(loan_amnt: float, person_income: float) -> float:
    """Loan/income ratio with the two-decimal precision used in the training data."""
    return min(1.0, max(0.01, round(loan_amnt / person_income, 2)))


def _build_feature_df(data: dict) -> pd.DataFrame:
    row = {}
    for col in NUMERIC_COLS:
        row[col] = float(data.get(col, 0.0))
    for col in CATEGORICAL_COLS:
        row[col] = str(data.get(col, ""))
    return pd.DataFrame([row])


def _sanitize(s: str, maxlen: int = 255) -> str:
    return bleach.clean(str(s)[:maxlen], strip=True)


# ---------------------------------------------------------------------------
# Heuristic fallback explanation (used when SHAP is unavailable)
# ---------------------------------------------------------------------------
def _heuristic_top_features(feature_row: dict, top_n: int = 5) -> list:
    """Create deterministic pseudo-contributions so explanation export is never empty."""

    def _to_float(name, default=0.0):
        try:
            return float(feature_row.get(name, default))
        except Exception:
            return float(default)

    loan_pct = _to_float("loan_percent_income", 0.0)
    income = _to_float("person_income", 0.0)
    loan_amnt = _to_float("loan_amnt", 0.0)
    cred_hist = _to_float("cb_person_cred_hist_length", 0.0)
    emp_len = _to_float("person_emp_length", 0.0)
    age = _to_float("person_age", 35.0)
    default_flag = str(feature_row.get("cb_person_default_on_file", "N")).upper()

    heuristics = [
        ("loan_percent_income", (loan_pct - 0.25) * 2.2),
        ("loan_amnt", (loan_amnt - 20000.0) / 120000.0),
        ("person_income", -(income - 60000.0) / 220000.0),
        ("cb_person_cred_hist_length", -(cred_hist - 8.0) / 20.0),
        ("person_emp_length", -(emp_len - 5.0) / 15.0),
        ("person_age", 0.20 if age < 25 else (-0.05 if age >= 35 else 0.03)),
        ("cb_person_default_on_file", 0.35 if default_flag == "Y" else -0.08),
    ]

    ranked = sorted(heuristics, key=lambda x: abs(x[1]), reverse=True)[:top_n]
    return [
        {"feature": f, "contribution": float(v), "method": "heuristic"}
        for f, v in ranked
    ]


def _explanation_method(features: list) -> str:
    """ "shap" only when every value came from SHAP; unlabelled legacy rows count as heuristic."""
    if features and all(f.get("method") == "shap" for f in features):
        return "shap"
    return "heuristic"


# ---------------------------------------------------------------------------
# SHAP explanation helper
# ---------------------------------------------------------------------------
def _shap_top_features(model, df, top_n: int = 5) -> list:
    feature_row = df.iloc[0].to_dict() if hasattr(df, "iloc") and len(df) > 0 else {}
    if not _ensure_shap_loaded() or _shap is None:
        return _heuristic_top_features(feature_row, top_n=top_n)
    try:
        is_pipeline = hasattr(model, "named_steps")

        if is_pipeline:
            # Pipeline model: extract preprocessor + classifier
            clf = model.named_steps.get("clf") or model[-1]
            pre = model.named_steps.get("pre") or model[:-1]
            X_pre = pre.transform(df)
            try:
                feat_names = list(pre.get_feature_names_out())
            except Exception:
                feat_names = [f"feature_{i}" for i in range(X_pre.shape[1])]
        else:
            # Plain classifier (canary model) — OHE-encode the raw df
            clf = model
            expected_cols = list(getattr(model, "feature_names_in_", []))
            encoded = pd.get_dummies(df)
            encoded = encoded.reindex(columns=expected_cols, fill_value=0)
            X_pre = encoded.values
            feat_names = expected_cols

        try:
            explainer = _shap.TreeExplainer(clf)
            shap_values = explainer.shap_values(X_pre)
            # index [1] = positive class (rejection)
            vals = (
                shap_values[1][0] if isinstance(shap_values, list) else shap_values[0]
            )
        except Exception:
            explainer = _shap.KernelExplainer(clf.predict_proba, X_pre[:1])
            sv = explainer.shap_values(X_pre, nsamples=100)
            vals = sv[1][0]

        # Derived and one-hot columns are added to the form field they come from
        totals: dict[str, float] = {}
        for name, value in zip(feat_names, vals):
            field = source_field(str(name))
            totals[field] = totals.get(field, 0.0) + float(value)
        pairs = sorted(totals.items(), key=lambda x: abs(x[1]), reverse=True)
        return [
            {"feature": f, "contribution": float(v), "method": "shap"}
            for f, v in pairs[:top_n]
        ]
    except Exception as exc:
        logger.warning("SHAP failed, using rule-based heuristic explanation: %s", exc)
        return _heuristic_top_features(feature_row, top_n=top_n)


# ---------------------------------------------------------------------------
# Adverse action notice builder
# ---------------------------------------------------------------------------
from compliance import ComplianceManager  # type: ignore[import]

try:
    _compliance = ComplianceManager()
    COMPLIANCE_AVAILABLE = True
except Exception:
    _compliance = None
    COMPLIANCE_AVAILABLE = False


def _adverse_action_notice(data: dict, shap_features: list) -> dict:
    reasons = []
    if data.get("loan_percent_income", 0) > 0.4:
        reasons.append("Gelir-borç oranı çok yüksek (loan_percent_income > %40)")
    if data.get("cb_person_cred_hist_length", 10) < 3:
        reasons.append("Kredi geçmişi çok kısa (< 3 yıl)")
    if data.get("cb_person_default_on_file", "N") == "Y":
        reasons.append("Geçmişte temerrüt kaydı mevcut")
    if data.get("person_emp_length", 5) < 2:
        reasons.append("İstihdam süresi çok kısa (< 2 yıl)")
    if data.get("person_income", 100000) < 30000:
        reasons.append("Yıllık gelir görece düşük")
    if not reasons and shap_features:
        reasons = [
            f"{sf['feature']} etkisi (katkı: {sf['contribution']:.3f})"
            for sf in shap_features[:3]
        ]
    recommendations = [
        "Mevcut borçlarınızı zamanında ödeyin",
        "Daha düşük bir kredi tutarı isteyin",
        "6-12 ay sonra yeniden deneyin",
    ]
    return {
        "notice": "OLUMSUZ KREDİ KARARI BİLDİRİMİ – ECOA/FCRA kapsamında bilgilendirme",
        "reasons": reasons[:5],
        "recommendations": recommendations,
    }


# ---------------------------------------------------------------------------
# PUBLIC endpoints
# ---------------------------------------------------------------------------


@health_bp.route("/health")
@limiter.exempt
def health():
    db_ok = True
    try:
        db.session.execute(db.text("SELECT 1"))
    except Exception:
        db_ok = False
    return jsonify(
        {
            "status": "up",
            "uptime_seconds": int(time.time() - APP_START_TS),
            "database": "connected" if db_ok else "disconnected",
            "model": "loaded" if (PRIMARY_MODEL is not None) else "not_loaded",
            "routing_mode": router.mode,
            "canary_loaded": CANARY_MODEL is not None,
            "timestamp": utcnow().isoformat(),
            "version": "2.0.0",
        }
    )


@lru_cache(maxsize=8)
def _md5_of_version(path: str, _mtime_ns: int) -> str:
    digest = _hashlib.md5(usedforsecurity=False)
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()[:12]


def _file_md5(path: str) -> str:
    """Model checksum, recomputed only when the file changes."""
    try:
        return _md5_of_version(path, os.stat(path).st_mtime_ns)
    except OSError:
        return "unavailable"


@credit_bp.route("/health/startup")
@jwt_required()
@require_roles("admin")
def health_startup():
    """Startup diagnostics for local troubleshooting and deployment checks."""

    def _safe_db_uri(uri: str) -> str:
        if not uri:
            return ""
        if "@" not in uri:
            return uri
        head, tail = uri.rsplit("@", 1)
        if "://" in head:
            scheme, _ = head.split("://", 1)
            return f"{scheme}://***@{tail}"
        return f"***@{tail}"

    def _db_ping() -> dict:
        try:
            db.session.execute(db.text("SELECT 1"))
            return {"ok": True, "latency_ms": None}
        except Exception as exc:
            return {"ok": False, "error": str(exc)[:120]}

    db_ping = _db_ping()

    return jsonify(
        {
            "status": "up" if db_ping["ok"] else "degraded",
            "uptime_seconds": round(time.time() - APP_START_TS, 2),
            "runtime": {
                "routing_mode": router.mode,
                "canary_loaded": CANARY_MODEL is not None,
                "shap_available": SHAP_AVAILABLE,
                "prometheus_enabled": PROM_AVAILABLE,
            },
            "database": db_ping,
            "artifacts": {
                "primary_model_exists": Path(PRODUCTION_MODEL_PATH).exists(),
                "primary_model_md5": (
                    _file_md5(PRODUCTION_MODEL_PATH)
                    if Path(PRODUCTION_MODEL_PATH).exists()
                    else None
                ),
                "primary_meta_exists": Path(PRODUCTION_META_PATH).exists(),
                "canary_model_exists": Path(CANARY_MODEL_PATH).exists(),
                "canary_model_md5": (
                    _file_md5(CANARY_MODEL_PATH)
                    if Path(CANARY_MODEL_PATH).exists()
                    else None
                ),
                "canary_meta_exists": Path(CANARY_META_PATH).exists(),
            },
            "config": {
                "database_uri": _safe_db_uri(
                    app.config.get("SQLALCHEMY_DATABASE_URI", "")
                ),
                "max_content_length": app.config.get("MAX_CONTENT_LENGTH"),
                "jwt_expires_seconds": int(
                    app.config["JWT_ACCESS_TOKEN_EXPIRES"].total_seconds()
                ),
            },
            "timestamp": utcnow().isoformat(),
        }
    )


# ---------------------------------------------------------------------------
# SIMULATOR endpoint  (/api/v2/simulate/approval)
# ---------------------------------------------------------------------------


def _simulation_default_base_row() -> dict:
    return {
        "person_age": 30,
        "person_income": 60000.0,
        "person_emp_length": 5,
        "loan_amnt": 20000.0,
        "loan_int_rate": 14.0,
        "loan_percent_income": 0.33,
        "cb_person_cred_hist_length": 4,
        "person_home_ownership": "RENT",
        "loan_intent": "PERSONAL",
        "loan_grade": "C",
        "cb_person_default_on_file": "N",
    }


def _load_simulation_context(base_application_id=None) -> tuple:
    base_row = _simulation_default_base_row()
    original_prediction = None

    if base_application_id:
        try:
            user = _resolve_user(get_jwt_identity())
            app_rec = (
                _visible_applications(user)
                .filter_by(id=int(base_application_id))
                .first()
            )
            if app_rec:
                base_row.update(
                    {
                        "person_age": int(app_rec.person_age or 30),
                        "person_income": float(app_rec.person_income or 60000),
                        "person_emp_length": int(app_rec.person_emp_length or 5),
                        "loan_amnt": float(app_rec.loan_amnt or 20000),
                        "loan_int_rate": float(
                            getattr(app_rec, "loan_int_rate", 14.0) or 14.0
                        ),
                        "loan_percent_income": float(
                            getattr(app_rec, "loan_percent_income", 0.33) or 0.33
                        ),
                        "cb_person_cred_hist_length": int(
                            app_rec.cb_person_cred_hist_length or 4
                        ),
                        "person_home_ownership": str(
                            app_rec.person_home_ownership or "RENT"
                        ),
                        "loan_intent": str(app_rec.loan_intent or "PERSONAL"),
                        "loan_grade": str(app_rec.loan_grade or "C"),
                        "cb_person_default_on_file": str(
                            app_rec.cb_person_default_on_file or "N"
                        ),
                    }
                )
                approval_prob = float(
                    getattr(app_rec, "approval_probability", 0.5) or 0.5
                )
                rejection_prob = float(
                    getattr(app_rec, "rejection_probability", 0.5) or 0.5
                )
                if approval_prob > 1:
                    approval_prob = approval_prob / 100.0
                if rejection_prob > 1:
                    rejection_prob = rejection_prob / 100.0
                original_prediction = {
                    "tahmin": app_rec.decision,
                    "onay_olasiligi": approval_prob,
                    "red_olasiligi": rejection_prob,
                }
        except Exception:
            pass

    return base_row, original_prediction


def _overrides_to_dollars(overrides: dict) -> dict:
    """Amounts typed by a user, converted from ``overrides["currency"]`` to model dollars."""
    currency = find_currency(overrides.get("currency")) or find_currency("USD")
    converted = dict(overrides)
    for field in ("person_income", "loan_amnt"):
        try:
            converted[field] = currency.to_model(float(overrides[field]))
        except (KeyError, TypeError, ValueError):
            continue  # missing or unreadable: handled like any other override
    return converted


def _apply_simulation_overrides(base_row: dict, overrides: dict) -> dict:
    updated = dict(base_row)
    _str_fields = {
        "person_home_ownership",
        "loan_intent",
        "loan_grade",
        "cb_person_default_on_file",
    }
    for k, v in (overrides or {}).items():
        if k not in updated:
            continue
        try:
            updated[k] = _sanitize(str(v), 32) if k in _str_fields else float(v)
        except Exception:
            pass

    updated["person_age"] = max(18, min(100, int(updated["person_age"])))
    updated["person_income"] = max(1, min(1_000_000, float(updated["person_income"])))
    updated["loan_amnt"] = max(500, min(500_000, float(updated["loan_amnt"])))
    updated["loan_int_rate"] = max(0.1, min(50.0, float(updated["loan_int_rate"])))
    updated["loan_percent_income"] = _loan_to_income(
        updated["loan_amnt"], updated["person_income"]
    )
    updated["person_emp_length"] = max(0, min(60, int(updated["person_emp_length"])))
    updated["cb_person_cred_hist_length"] = max(
        0, min(60, int(updated["cb_person_cred_hist_length"]))
    )
    return updated


def _simulate_from_base_row(base_row: dict, route_key: str = "simulate") -> dict:
    from app.utils.data_utils import engineer_features

    df_sim = engineer_features(pd.DataFrame([base_row]))
    result = router.route(df_sim, route_key=route_key)
    return {
        "tahmin": result["tahmin"],
        "onay_olasiligi": round(result["onay_olasiligi"], 4),
        "red_olasiligi": round(result["red_olasiligi"], 4),
        "threshold": result["threshold"],
        "model_routing": result.get("model_routing"),
    }


@credit_bp.route("/api/v2/ai-risk-assistant", methods=["POST"])
@jwt_required()
@limiter.limit("50 per hour")
def ai_risk_assistant():
    """Answer questions about a decision in plain language, based on the stored record."""
    payload = request.get_json(silent=True) or {}
    question = str(payload.get("question") or "").strip()[:500]
    if not question:
        return jsonify({"error": "Lütfen bir soru yazın."}), 400

    decision = None
    application_id = str(payload.get("application_id") or "")
    if application_id.isdigit():
        user = _resolve_user(get_jwt_identity())
        record = _visible_applications(user).filter_by(id=int(application_id)).first()
        if record:
            decision = _plain_decision(record)

    return jsonify(
        {
            "answer": answer_question(question, decision),
            "context_used": decision is not None,
        }
    )


@credit_bp.route("/api/v2/simulate/approval", methods=["POST"])
@jwt_required()
@limiter.limit("60 per hour")
def simulate_approval():
    """
    Re-evaluate what the model would predict if specific features were different.
    Does NOT write to DB — read-only simulation.

    POST /api/v2/simulate/approval
    {
        "base_application_id": 123,     # optional – load feature baseline from existing application
        "overrides": {                   # feature overrides to apply on top of baseline
            "person_income": 80000,
            "loan_amnt": 20000,
            "loan_int_rate": 12.5,
            "loan_percent_income": 0.25,
            "person_age": 35,
            "person_emp_length": 5,
            "cb_person_cred_hist_length": 4,
            "person_home_ownership": "RENT",
            "loan_intent": "PERSONAL",
            "loan_grade": "B",
            "cb_person_default_on_file": "N"
        }
    }
    """
    if PRIMARY_MODEL is None:
        return jsonify({"error": "Model not loaded"}), 503

    data = request.get_json(silent=True) or {}
    overrides = data.get("overrides")
    if not isinstance(overrides, dict) or not overrides:
        return jsonify({"error": "overrides dict is required"}), 400
    base_application_id = data.get("base_application_id")
    try:
        base_row, original_prediction = _load_simulation_context(base_application_id)
        base_row = _apply_simulation_overrides(
            base_row, _overrides_to_dollars(overrides)
        )
    except Exception as exc:
        return jsonify({"error": f"Invalid override value: {exc}"}), 400

    simulated = _simulate_from_base_row(base_row, route_key="simulate")

    delta = None
    if original_prediction:
        delta = round(
            simulated["onay_olasiligi"] - original_prediction["onay_olasiligi"], 4
        )

    return jsonify(
        {
            "simulated": simulated,
            "original": original_prediction,
            "approval_probability_delta": delta,
            "features_used": base_row,
            "overrides_applied": list(overrides.keys()),
            "base_application_id": base_application_id,
            "note": "Simulation only — no data was written to the database.",
        }
    )


@credit_bp.route("/api/v2/simulate/improvement-options", methods=["POST"])
@jwt_required()
@limiter.limit("60 per hour")
def simulate_improvement_options():
    """Return ranked scenario suggestions that may improve approval probability."""
    if PRIMARY_MODEL is None:
        return jsonify({"error": "Model not loaded"}), 503

    data = request.get_json(silent=True) or {}
    base_application_id = data.get("base_application_id")
    raw_overrides = data.get("overrides")
    base_overrides: dict = raw_overrides if isinstance(raw_overrides, dict) else {}

    base_row, original_prediction = _load_simulation_context(base_application_id)
    base_row = _apply_simulation_overrides(
        base_row, _overrides_to_dollars(base_overrides)
    )
    original_sim = original_prediction or _simulate_from_base_row(
        base_row, route_key="simulate_improve_base"
    )

    approval_paths = []
    if original_sim["tahmin"] != "ONAYLANDI":
        approval_paths = find_approval_paths(
            base_row,
            _apply_simulation_overrides,
            PRIMARY_MODEL,
            PRIMARY_THRESHOLD,
            find_currency(base_overrides.get("currency")) or find_currency("USD"),
        )

    # Interest rate and loan grade are excluded from the model as leakage columns,
    # so scenarios that change them could never affect the result.
    candidate_scenarios = [
        {
            "code": "lower_loan_10",
            "title": "Kredi tutarını %10 azaltırsanız",
            "description": "Talep edilen kredi miktarini %10 dusurmek risk oranini iyilestirebilir.",
            "overrides": {
                "loan_amnt": round(float(base_row["loan_amnt"]) * 0.90, 2),
            },
        },
        {
            "code": "increase_income_15",
            "title": "Yıllık geliriniz %15 daha yüksek olursa",
            "description": "Ek gelir veya ortak gelir ile onay olasiligi yukselebilir.",
            "overrides": {
                "person_income": round(float(base_row["person_income"]) * 1.15, 2),
            },
        },
        {
            "code": "lower_loan_25",
            "title": "Kredi tutarını %25 azaltırsanız",
            "description": "Daha belirgin bir tutar indirimi kredi/gelir oranini dusurur.",
            "overrides": {
                "loan_amnt": round(float(base_row["loan_amnt"]) * 0.75, 2),
            },
        },
    ]

    evaluated = []
    for scenario in candidate_scenarios:
        scenario_overrides = cast(dict, scenario.get("overrides") or {})
        scenario_row = _apply_simulation_overrides(base_row, scenario_overrides)
        simulated = _simulate_from_base_row(
            scenario_row, route_key=f"simulate_{scenario['code']}"
        )
        delta = round(simulated["onay_olasiligi"] - original_sim["onay_olasiligi"], 4)
        evaluated.append(
            {
                "code": scenario["code"],
                "title": scenario["title"],
                "description": scenario["description"],
                "overrides": scenario["overrides"],
                "simulated": simulated,
                "approval_probability_delta": delta,
            }
        )

    evaluated.sort(
        key=lambda item: (
            item["approval_probability_delta"],
            item["simulated"]["onay_olasiligi"],
        ),
        reverse=True,
    )

    return jsonify(
        {
            "status": "ok",
            "base_application_id": base_application_id,
            "original": original_sim,
            "suggestions": evaluated[:3],
            "approval_paths": approval_paths,
            "note": "Suggestions are heuristic scenario simulations only.",
        }
    )


@credit_bp.route("/api/v2/applications/history")
@jwt_required()
@limiter.limit("120 per hour")
def applications_history():
    """Return recent applications for current user (or all for admin)."""
    identity = get_jwt_identity()
    user = User.query.filter_by(username=identity).first()
    if not user:
        return jsonify({"error": "User not found"}), 404

    try:
        limit = int(request.args.get("limit", 20))
    except Exception:
        limit = 20
    limit = max(1, min(limit, 100))

    q = _visible_applications(user)
    if request.args.get("needs_review") == "1":
        q = q.filter(_needs_review_filter())

    rows = q.order_by(Application.created_at.desc()).limit(limit).all()
    items = []
    for row in rows:
        dec_val = row.final_decision or row.decision
        is_approved = dec_val in ("ONAYLANDI", "Approved")
        risk_val = (
            row.risk_score if row.risk_score is not None else row.rejection_probability
        )
        items.append(
            {
                "id": row.id,
                "application_id": row.id,
                "applicant_name": row.applicant_name or f"Başvuru #{row.id}",
                "customer_id": row.applicant_name
                or row.applicant_id
                or f"Müşteri #{row.id}",
                "loan_amnt": entered_amount(row, "loan_amnt"),
                "decision": "Approved" if is_approved else "Rejected",
                "raw_decision": dec_val,
                "is_overridden": bool(row.is_overridden),
                "evaluated_by": row.analyst.username if row.analyst else None,
                "needs_review": _needs_review(row),
                "risk_score": float(risk_val) if risk_val is not None else 0.0,
                "model_used": row.model_version or "XGBoost",
                "approval_probability": row.approval_probability,
                "rejection_probability": row.rejection_probability,
                "created_at": row.created_at.isoformat() if row.created_at else None,
                "currency": row.currency or "USD",
                "form_data": {
                    "customer_id": row.applicant_name or row.applicant_id,
                    "person_age": row.person_age,
                    "person_income": entered_amount(row, "person_income"),
                    "person_emp_length": row.person_emp_length,
                    "loan_amnt": entered_amount(row, "loan_amnt"),
                    "loan_int_rate": row.loan_int_rate,
                    "loan_percent_income": row.loan_percent_income,
                    "cb_person_cred_hist_length": row.cb_person_cred_hist_length,
                    "person_home_ownership": row.person_home_ownership,
                    "loan_intent": row.loan_intent,
                    "loan_grade": row.loan_grade,
                    "cb_person_default_on_file": row.cb_person_default_on_file,
                },
            }
        )

    return jsonify(
        {
            "status": "ok",
            "applications": items,
            "count": len(items),
        }
    )


@credit_bp.route(
    "/api/v2/applications/<int:application_id>/report/pdf", methods=["GET"]
)
@jwt_required()
@limiter.limit("60 per hour")
def download_credit_report_pdf(application_id: int):
    """Generates and downloads an executive PDF credit report for an application."""
    identity = get_jwt_identity()
    user = User.query.filter_by(username=identity).first()
    if not user:
        return jsonify({"error": "User not found"}), 404

    q = Application.query.filter_by(id=application_id)
    if user.role != "admin":
        q = q.filter_by(analyst_id=user.id)
    app_record = q.first()
    if not app_record:
        return jsonify({"error": "Application not found"}), 404

    try:
        from app.services.pdf_report_service import generate_credit_report_pdf

        pdf_data = generate_credit_report_pdf(
            app_record, analyst_user=user, di_ratio=_current_di_ratio()
        )
        filename = f"FinWise_Kredi_Raporu_FW-{app_record.id:06d}.pdf"
        return Response(
            pdf_data,
            mimetype="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Length": str(len(pdf_data)),
            },
        )
    except Exception as exc:
        logger.error(
            "PDF generation failed for application %s: %s", application_id, exc
        )
        return jsonify({"error": "PDF rapor üretimi başarısız"}), 500


@credit_bp.route(
    "/api/v2/applications/history/<int:application_id>", methods=["DELETE"]
)
@jwt_required()
@limiter.limit("120 per hour")
def applications_history_delete(application_id: int):
    identity = get_jwt_identity()
    user = User.query.filter_by(username=identity).first()
    if not user:
        return jsonify({"error": "User not found"}), 404

    q = Application.query.filter_by(id=application_id)
    if user.role != "admin":
        q = q.filter_by(analyst_id=user.id)

    row = q.first()
    if not row:
        return jsonify({"error": "Application not found"}), 404

    db.session.delete(row)
    db.session.add(
        AuditLog(
            user_id=user.id,
            event_type="history_delete",
            event_detail=json.dumps({"deleted_id": application_id}),
            endpoint=request.path,
            method=request.method,
            ip_address=request.remote_addr,
            user_agent=request.user_agent.string[:255] if request.user_agent else None,
            status_code=200,
        )
    )
    db.session.commit()
    logger.info(
        "History record deleted user=%s application_id=%s", identity, application_id
    )
    return jsonify({"status": "ok", "deleted_id": application_id})


@credit_bp.route("/api/v2/applications/history/clear", methods=["POST", "DELETE"])
@jwt_required()
@limiter.limit("60 per hour")
def applications_history_clear():
    identity = get_jwt_identity()
    user = User.query.filter_by(username=identity).first()
    if not user:
        return jsonify({"error": "User not found"}), 404

    q = Application.query
    if user.role != "admin":
        q = q.filter_by(analyst_id=user.id)

    rows = q.all()
    deleted = len(rows)
    for row in rows:
        db.session.delete(row)
    db.session.add(
        AuditLog(
            user_id=user.id,
            event_type="history_clear",
            event_detail=json.dumps({"deleted_count": deleted}),
            endpoint=request.path,
            method=request.method,
            ip_address=request.remote_addr,
            user_agent=request.user_agent.string[:255] if request.user_agent else None,
            status_code=200,
        )
    )
    db.session.commit()
    logger.info("History cleared user=%s deleted_count=%s", identity, deleted)

    return jsonify({"status": "ok", "deleted_count": deleted})


@credit_bp.route("/metrics")
@limiter.exempt
def metrics():
    if not PROM_AVAILABLE or generate_latest is None:
        return Response("Prometheus not available\n", status=503, mimetype="text/plain")
    # Dynamic fairness metrics from DB
    try:
        total = Application.query.count() or 1
        rejected = Application.query.filter_by(decision="REDDEDİLDİ").count()
        _prom_rejection_rate.set(rejected / total)
        _prom_daily_apps._value.set(total)
    except Exception:
        pass
    try:
        from app.services.fairness_service import FairnessService

        fairness = FairnessService.summarize_applications()
        rates = fairness["approval_rates"]
        # NaN instead of 0 so that missing data does not trigger the fairness alerts.
        nan = float("nan")
        _prom_di_ratio.set(
            nan if fairness["di_ratio"] is None else fairness["di_ratio"]
        )
        _prom_approval_rate_protected.set(rates.get("Q1", nan))
        _prom_approval_rate_reference.set(rates.get("Q5", nan))
    except Exception as exc:
        logger.warning("Fairness metrics unavailable: %s", exc)
    # Adapter telemetry
    try:
        from bank_offer_adapters import get_offer_adapter_stats as _get_adapter_stats

        _astats = _get_adapter_stats()
        _prom_adapter_fallback.set(_astats["total"]["fallback_count"])
        for _bc, _bv in _astats["banks"].items():
            _prom_adapter_attempts.labels(bank_code=_bc).set(_bv["attempts"])
            _prom_adapter_success.labels(bank_code=_bc).set(_bv["success"])
            _prom_adapter_fail.labels(bank_code=_bc).set(_bv["fail"])
    except Exception:
        pass
    raw = generate_latest(_prom_registry)
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return Response(raw, status=200, mimetype=CONTENT_TYPE_LATEST)


# ---------------------------------------------------------------------------
# AUTH endpoints
# ---------------------------------------------------------------------------


@auth_bp.route("/auth/register", methods=["POST"])
@limiter.limit("10 per hour")
def auth_register():
    mode = _registration_mode()
    if mode == "closed":
        _write_audit_event(
            event_type="auth_register_blocked",
            identity="",
            detail={"reason": "registration_closed", "mode": mode},
            status_code=403,
        )
        return jsonify({"error": "Public registration is disabled"}), 403

    data = request.get_json(silent=True) or {}
    username = _sanitize(data.get("username", ""))
    password = str(data.get("password") or "")
    email = _sanitize(data.get("email", f"{username}@finwise.local"))
    invite_code = str(data.get("invite_code", "")).strip()

    if not username or not password:
        return jsonify({"error": "username and password required"}), 400
    if data.get("privacy_notice_accepted") is not True:
        return jsonify({"error": "privacy notice must be accepted"}), 400
    if not USERNAME_PATTERN.match(username):
        return jsonify({"error": "invalid username"}), 400
    if not _is_valid_email(email):
        return jsonify({"error": "valid email is required"}), 400
    if not _is_strong_password(password):
        return (
            jsonify(
                {
                    "error": "password must be at least 10 chars and include upper/lowercase letters and digits"
                }
            ),
            400,
        )

    allowed_domains = _allowed_registration_domains()
    domain = _email_domain(email)
    if mode == "invite_only":
        expected = str(os.getenv("REGISTRATION_INVITE_CODE", "")).strip()
        if not expected or invite_code != expected:
            _write_audit_event(
                event_type="auth_register_denied",
                identity=username,
                detail={
                    "reason": "invalid_invite",
                    "mode": mode,
                    "email_domain": domain,
                },
                status_code=403,
            )
            return jsonify({"error": "valid invite code is required"}), 403

    if mode == "domain_restricted":
        if not allowed_domains:
            return jsonify({"error": "registration domains are not configured"}), 500
        if domain not in allowed_domains:
            _write_audit_event(
                event_type="auth_register_denied",
                identity=username,
                detail={
                    "reason": "domain_not_allowed",
                    "mode": mode,
                    "email_domain": domain,
                },
                status_code=403,
            )
            return jsonify({"error": "email domain is not allowed"}), 403

    # Self-signup always lands as analyst. Elevated roles are admin-only.
    role = "analyst"

    if User.query.filter(db.func.lower(User.username) == username.lower()).first():
        return jsonify({"error": "username already exists"}), 409

    if User.query.filter_by(email=email).first():
        return jsonify({"error": "email already exists"}), 409

    user = User(
        username=username,
        email=email,
        password_hash=generate_password_hash(password),
        role=role,
        privacy_notice_version=PRIVACY_NOTICE_VERSION,
        privacy_notice_accepted_at=utcnow(),
    )
    db.session.add(user)
    db.session.commit()
    _write_audit_event(
        event_type="auth_register_success",
        identity=username,
        detail={"username": username, "email": email, "mode": mode, "role": role},
        status_code=201,
    )
    return (
        jsonify({"message": "Kullanıcı başarıyla oluşturuldu", "username": username}),
        201,
    )


@auth_bp.route("/auth/admin/create-user", methods=["POST"])
@jwt_required()
@require_roles("admin")
@limiter.limit("30 per hour")
def auth_admin_create_user():
    data = request.get_json(silent=True) or {}
    username = _sanitize(data.get("username", ""))
    password = str(data.get("password") or "")
    email = _sanitize(data.get("email", f"{username}@finwise.local"))
    role = str(data.get("role", "analyst")).strip().lower()

    if not username or not password:
        return jsonify({"error": "username and password required"}), 400
    if not _is_valid_email(email):
        return jsonify({"error": "valid email is required"}), 400
    if role not in ("analyst", "manager", "admin"):
        return jsonify({"error": "role must be analyst, manager or admin"}), 400
    if not _is_strong_password(password):
        return (
            jsonify(
                {
                    "error": "password must be at least 10 chars and include upper/lowercase letters and digits"
                }
            ),
            400,
        )

    if User.query.filter_by(username=username).first():
        return jsonify({"error": "username already exists"}), 409
    if User.query.filter_by(email=email).first():
        return jsonify({"error": "email already exists"}), 409

    user = User(
        username=username,
        email=email,
        password_hash=generate_password_hash(password),
        role=role,
    )
    db.session.add(user)
    db.session.commit()

    actor = get_jwt_identity() or ""
    _write_audit_event(
        event_type="auth_admin_create_user_success",
        identity=actor,
        detail={
            "created_username": username,
            "created_email": email,
            "created_role": role,
        },
        status_code=201,
    )
    return jsonify({"message": "User created", "username": username, "role": role}), 201


@auth_bp.route("/auth/admin/users")
@jwt_required()
@require_roles("admin")
@limiter.limit("300 per hour")
def auth_admin_list_users():
    """All accounts with their number of evaluated applications."""
    counts = dict(
        db.session.query(Application.analyst_id, db.func.count(Application.id))
        .group_by(Application.analyst_id)
        .all()
    )
    return jsonify(
        {
            "users": [
                {
                    "id": u.id,
                    "username": u.username,
                    "email": u.email,
                    "role": u.role,
                    "is_active": bool(u.is_active),
                    "last_login": u.last_login.isoformat() if u.last_login else None,
                    "application_count": counts.get(u.id, 0),
                    "two_factor_enabled": bool(u.totp_secret),
                }
                for u in User.query.order_by(User.username).all()
            ]
        }
    )


@auth_bp.route("/auth/admin/users/<int:user_id>", methods=["PATCH"])
@jwt_required()
@require_roles("admin")
@limiter.limit("60 per hour")
def auth_admin_update_user(user_id: int):
    """Change role, open/close the account or set a new password."""
    actor = _resolve_user(get_jwt_identity())
    target = db.session.get(User, user_id)
    if target is None:
        return jsonify({"error": "Kullanıcı bulunamadı."}), 404
    # Protects against locking out the last administrator by mistake
    if target.id == actor.id:
        return jsonify({"error": "Kendi hesabınızı buradan değiştiremezsiniz."}), 400

    data = request.get_json(silent=True) or {}
    changes = {}
    if "role" in data:
        if data["role"] not in ("analyst", "manager", "admin"):
            return jsonify({"error": "Geçersiz yetki."}), 400
        changes["role"] = data["role"]
    if "is_active" in data:
        if not isinstance(data["is_active"], bool):
            return jsonify({"error": "Geçersiz hesap durumu."}), 400
        changes["is_active"] = data["is_active"]
    new_password = data.get("new_password")
    if new_password is not None and not (
        isinstance(new_password, str) and _is_strong_password(new_password)
    ):
        return (
            jsonify(
                {
                    "error": "Şifre en az 10 karakter olmalı; büyük harf, küçük harf ve rakam içermelidir."
                }
            ),
            400,
        )
    reset_two_factor = data.get("reset_two_factor") is True
    if not changes and new_password is None and not reset_two_factor:
        return jsonify({"error": "Değiştirilecek bilgi gönderilmedi."}), 400

    for name, value in changes.items():
        setattr(target, name, value)
    if new_password is not None:
        target.password_hash = generate_password_hash(new_password)
    if reset_two_factor:
        # For a lost phone without recovery codes; the person sets it up again
        _clear_two_factor(target)
        changes["two_factor_reset"] = True
    if (
        new_password is not None
        or changes.get("is_active") is False
        or reset_two_factor
    ):
        _close_sessions(target.id)
    db.session.commit()
    _write_audit_event(
        event_type="auth_admin_update_user",
        identity=actor.username,
        detail={
            "target": target.username,
            **changes,
            "password_changed": new_password is not None,
        },
    )
    return jsonify({"message": "Kullanıcı güncellendi"})


@auth_bp.route("/auth/admin/audit-log")
@jwt_required()
@require_roles("admin")
@limiter.limit("300 per hour")
def auth_admin_audit_log():
    """Latest recorded actions, newest first."""
    rows = (
        db.session.query(AuditLog, User.username)
        .outerjoin(User, AuditLog.user_id == User.id)
        .order_by(AuditLog.id.desc())
        .limit(100)
        .all()
    )
    return jsonify(
        {
            "entries": [
                {
                    "id": log.id,
                    "event_type": log.event_type,
                    "username": username,
                    "application_id": log.application_id,
                    "created_at": (
                        log.created_at.isoformat() if log.created_at else None
                    ),
                }
                for log, username in rows
            ]
        }
    )


@auth_bp.route("/auth/admin/registration-policy")
@jwt_required()
@require_roles("admin")
@limiter.limit("60 per hour")
def auth_admin_registration_policy():
    mode = _registration_mode()
    domains = sorted(_allowed_registration_domains())
    invite_configured = bool(str(os.getenv("REGISTRATION_INVITE_CODE", "")).strip())
    actor = get_jwt_identity() or ""

    _write_audit_event(
        event_type="auth_admin_registration_policy_view",
        identity=actor,
        detail={
            "mode": mode,
            "domains_count": len(domains),
            "invite_configured": invite_configured,
        },
        status_code=200,
    )

    return jsonify(
        {
            "registration_mode": mode,
            "allow_public_registration_legacy": _parse_bool(
                "ALLOW_PUBLIC_REGISTRATION", False
            ),
            "invite_code_configured": invite_configured,
            "allowed_email_domains": domains,
            "self_signup_role": "analyst",
            "admin_create_user_endpoint": "/auth/admin/create-user",
        }
    )


@auth_bp.route("/auth/login", methods=["POST"])
@limiter.limit("20 per hour")
def auth_login():
    data = request.get_json(silent=True) or {}
    username = _sanitize(data.get("username", ""))
    password = data.get("password", "")
    t0 = time.time()

    if not username or not isinstance(password, str) or not password:
        _write_audit_event(
            event_type="auth_login_bad_request",
            identity=username,
            detail={
                "username_present": bool(username),
                "password_present": bool(password),
            },
            status_code=400,
            response_time_ms=(time.time() - t0) * 1000.0,
        )
        return jsonify({"error": "Username and password are required"}), 400

    blocked, retry_after = _is_auth_temporarily_blocked(username)
    if blocked:
        _write_audit_event(
            event_type="auth_login_blocked",
            identity=username,
            detail={"username": username, "retry_after_seconds": retry_after},
            status_code=429,
            response_time_ms=(time.time() - t0) * 1000.0,
        )
        return (
            jsonify(
                {
                    "error": "Too many failed login attempts",
                    "retry_after_seconds": retry_after,
                }
            ),
            429,
        )

    user = User.query.filter_by(username=username, is_active=True).first()

    if not user or not check_password_hash(user.password_hash, password):
        _register_auth_failure(username)
        _write_audit_event(
            event_type="auth_login_failed",
            identity=username,
            detail={"username": username},
            status_code=401,
            response_time_ms=(time.time() - t0) * 1000.0,
        )
        return jsonify({"error": "Invalid credentials"}), 401

    _clear_auth_failures(username)

    if user.totp_secret:
        # The password was right; the session opens only after the code from the phone
        return jsonify(
            {
                "two_factor_required": True,
                "challenge": _two_factor_serializer().dumps(
                    {"uid": user.id, "cred": _credential_fingerprint(user)}
                ),
            }
        )
    return _complete_login(user, t0)


def _complete_login(user, t0: float, two_factor: bool = False):
    user.last_login = utcnow()
    db.session.commit()
    token = _issue_token(user)
    _write_audit_event(
        event_type="auth_login_success",
        identity=user.username,
        detail={"username": user.username, "role": user.role, "two_factor": two_factor},
        status_code=200,
        response_time_ms=(time.time() - t0) * 1000.0,
    )
    return jsonify(
        {
            "access_token": token,
            "token_type": "Bearer",
            "username": user.username,
            "role": user.role,
        }
    )


def _two_factor_serializer():
    from itsdangerous import URLSafeTimedSerializer

    return URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="finwise-2fa-login")


def _check_second_factor(user, code) -> bool:
    """A code from the authenticator app or an unused recovery code; consumes it."""
    from app.services import two_factor

    secret = two_factor.unseal(user.totp_secret, app.config["SECRET_KEY"])
    step = two_factor.matching_step(secret, code, user.totp_last_step)
    if step is not None:
        user.totp_last_step = step
        return True
    remaining = two_factor.use_recovery_code(user.recovery_codes or [], code)
    if remaining is not None:
        user.recovery_codes = remaining
        return True
    return False


@auth_bp.route("/auth/login/2fa", methods=["POST"])
@limiter.limit("20 per hour")
def auth_login_two_factor():
    """Second step of a login: the code from the authenticator app."""
    from itsdangerous import BadSignature, SignatureExpired

    t0 = time.time()
    data = request.get_json(silent=True) or {}
    try:
        claim = _two_factor_serializer().loads(
            str(data.get("challenge", "")), max_age=300
        )
    except SignatureExpired:
        return jsonify({"error": "Süre doldu. Lütfen yeniden giriş yapın."}), 401
    except BadSignature:
        return jsonify({"error": "Geçersiz istek. Lütfen yeniden giriş yapın."}), 401
    user = db.session.get(User, claim.get("uid"))
    if (
        user is None
        or not user.is_active
        or not user.totp_secret
        or claim.get("cred") != _credential_fingerprint(user)
    ):
        return jsonify({"error": "Geçersiz istek. Lütfen yeniden giriş yapın."}), 401

    blocked, retry_after = _is_auth_temporarily_blocked(user.username)
    if blocked:
        return (
            jsonify(
                {
                    "error": "Too many failed login attempts",
                    "retry_after_seconds": retry_after,
                }
            ),
            429,
        )
    if not _check_second_factor(user, data.get("code")):
        _register_auth_failure(user.username)
        _write_audit_event(
            event_type="auth_login_failed",
            identity=user.username,
            detail={"username": user.username, "reason": "wrong_two_factor_code"},
            status_code=401,
        )
        return jsonify({"error": "Kod hatalı. Uygulamadaki güncel kodu yazın."}), 401
    _clear_auth_failures(user.username)
    return _complete_login(user, t0, two_factor=True)


@auth_bp.route("/auth/2fa/setup", methods=["POST"])
@jwt_required()
@limiter.limit("10 per hour")
def auth_two_factor_setup():
    """Starts turning on two-step verification: a new secret shown as a QR code."""
    from app.services import two_factor

    user = _resolve_user(get_jwt_identity())
    data = request.get_json(silent=True) or {}
    if not user or not check_password_hash(
        user.password_hash, str(data.get("password", ""))
    ):
        return jsonify({"error": "Şifreniz hatalı"}), 400
    if user.totp_secret:
        return jsonify({"error": "İki adımlı doğrulama zaten açık"}), 400
    secret = two_factor.new_secret()
    user.totp_pending_secret = two_factor.seal(secret, app.config["SECRET_KEY"])
    db.session.commit()
    uri = two_factor.provisioning_uri(secret, user.username)
    return jsonify({"secret": secret, "uri": uri, "qr": two_factor.qr_data_uri(uri)})


@auth_bp.route("/auth/2fa/enable", methods=["POST"])
@jwt_required()
@limiter.limit("20 per hour")
def auth_two_factor_enable():
    """Finishes the setup once the phone shows a correct code; returns recovery codes."""
    from app.services import two_factor

    user = _resolve_user(get_jwt_identity())
    if not user or not user.totp_pending_secret:
        return jsonify({"error": "Önce kurulumu başlatın"}), 400
    secret = two_factor.unseal(user.totp_pending_secret, app.config["SECRET_KEY"])
    step = two_factor.matching_step(
        secret, (request.get_json(silent=True) or {}).get("code")
    )
    if step is None:
        return jsonify({"error": "Kod hatalı. Uygulamadaki güncel kodu yazın."}), 400
    codes, hashes = two_factor.new_recovery_codes()
    user.totp_secret = user.totp_pending_secret
    user.totp_pending_secret = None
    user.totp_enabled_at = utcnow()
    user.totp_last_step = step
    user.recovery_codes = hashes
    db.session.commit()
    _write_audit_event(event_type="auth_two_factor_enabled", identity=user.username)
    return jsonify({"message": "İki adımlı doğrulama açıldı", "recovery_codes": codes})


@auth_bp.route("/auth/2fa/disable", methods=["POST"])
@jwt_required()
@limiter.limit("10 per hour")
def auth_two_factor_disable():
    user = _resolve_user(get_jwt_identity())
    data = request.get_json(silent=True) or {}
    if not user or not check_password_hash(
        user.password_hash, str(data.get("password", ""))
    ):
        return jsonify({"error": "Şifreniz hatalı"}), 400
    if not user.totp_secret:
        return jsonify({"error": "İki adımlı doğrulama zaten kapalı"}), 400
    if not _check_second_factor(user, data.get("code")):
        db.session.rollback()
        return jsonify({"error": "Kod hatalı. Uygulamadaki güncel kodu yazın."}), 400
    _clear_two_factor(user)
    db.session.commit()
    _write_audit_event(event_type="auth_two_factor_disabled", identity=user.username)
    return jsonify({"message": "İki adımlı doğrulama kapatıldı"})


def _clear_two_factor(user) -> None:
    user.totp_secret = None
    user.totp_pending_secret = None
    user.totp_enabled_at = None
    user.totp_last_step = None
    user.recovery_codes = None


def _device_name(user_agent: str | None) -> str:
    """ "Chrome, Windows" from a browser's user agent text."""
    text = user_agent or ""
    browser = next(
        (
            name
            for key, name in (
                ("Edg/", "Edge"),
                ("OPR/", "Opera"),
                ("Firefox/", "Firefox"),
                ("Chrome/", "Chrome"),
                ("Safari/", "Safari"),
            )
            if key in text
        ),
        "Bilinmeyen tarayıcı",
    )
    system = next(
        (
            name
            for key, name in (
                ("Windows", "Windows"),
                ("Android", "Android"),
                ("iPhone", "iPhone"),
                ("iPad", "iPad"),
                ("Mac OS", "macOS"),
                ("Linux", "Linux"),
            )
            if key in text
        ),
        "bilinmeyen sistem",
    )
    return f"{browser}, {system}"


@auth_bp.route("/auth/sessions")
@jwt_required()
def auth_sessions():
    """Open login sessions of the person, the current one first."""
    user = _resolve_user(get_jwt_identity())
    current = _current_session_id()
    rows = (
        UserSession.query.filter(
            UserSession.user_id == user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utcnow(),
        )
        .order_by(UserSession.last_seen_at.desc())
        .all()
    )
    rows.sort(key=lambda s: s.id != current)
    return jsonify(
        {
            "sessions": [
                {
                    "id": s.id,
                    "current": s.id == current,
                    "device": _device_name(s.user_agent),
                    "ip": s.ip_address,
                    "created_at": s.created_at.isoformat(),
                    "last_seen_at": s.last_seen_at.isoformat(),
                }
                for s in rows
            ]
        }
    )


@auth_bp.route("/auth/sessions/<int:session_id>", methods=["DELETE"])
@jwt_required()
def auth_close_session(session_id: int):
    user = _resolve_user(get_jwt_identity())
    session = db.session.get(UserSession, session_id)
    if session is None or session.user_id != user.id:
        return jsonify({"error": "Oturum bulunamadı"}), 404
    session.revoked_at = session.revoked_at or utcnow()
    db.session.commit()
    _write_audit_event(
        event_type="auth_session_closed",
        identity=user.username,
        detail={"session": session_id},
    )
    return jsonify({"message": "Oturum kapatıldı"})


@auth_bp.route("/auth/sessions/close-others", methods=["POST"])
@jwt_required()
def auth_close_other_sessions():
    user = _resolve_user(get_jwt_identity())
    closed = _close_sessions(user.id, keep=_current_session_id())
    db.session.commit()
    _write_audit_event(
        event_type="auth_other_sessions_closed",
        identity=user.username,
        detail={"closed": closed},
    )
    return jsonify({"message": "Diğer oturumlar kapatıldı", "closed": closed})


@auth_bp.route("/auth/logout", methods=["POST"])
@jwt_required()
def auth_logout():
    session = db.session.get(UserSession, _current_session_id() or 0)
    if session is not None:
        session.revoked_at = session.revoked_at or utcnow()
        db.session.commit()
    return jsonify({"message": "Çıkış yapıldı"})


@auth_bp.route("/auth/me", methods=["GET"])
@jwt_required()
def auth_me():
    identity = get_jwt_identity() or ""
    user = User.query.filter_by(username=identity).first()
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    evaluated_count = 0
    try:
        evaluated_count = Application.query.filter_by(analyst_id=user.id).count()
    except Exception:
        pass

    # Like online banking: the previous login and what happened since, so the person
    # notices a login that was not theirs
    logins = (
        AuditLog.query.filter(
            AuditLog.user_id == user.id,
            AuditLog.event_type.in_(["auth_login_success", "auth_login_failed"]),
        )
        .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
        .limit(10)
        .all()
    )
    successes = [e for e in logins if e.event_type == "auth_login_success"]
    previous = successes[1].created_at if len(successes) > 1 else None
    failed_since = (
        AuditLog.query.filter(
            AuditLog.user_id == user.id,
            AuditLog.event_type == "auth_login_failed",
            AuditLog.created_at > previous,
        ).count()
        if previous
        else 0
    )

    return jsonify(
        {
            "id": user.id,
            "username": user.username,
            "email": user.email,
            "role": user.role,
            "is_active": user.is_active,
            "created_at": (
                user.created_at.isoformat()
                if getattr(user, "created_at", None)
                else None
            ),
            "last_login": (
                user.last_login.isoformat()
                if getattr(user, "last_login", None)
                else None
            ),
            "evaluated_count": evaluated_count,
            "two_factor_enabled": bool(user.totp_secret),
            "recovery_codes_left": len(user.recovery_codes or []),
            "previous_login": previous.isoformat() if previous else None,
            "failed_logins_since_previous": failed_since,
            "recent_logins": [
                {
                    "at": e.created_at.isoformat(),
                    "success": e.event_type == "auth_login_success",
                    "ip": e.ip_address,
                }
                for e in logins
            ],
        }
    )


@auth_bp.route("/auth/change-password", methods=["POST"])
@jwt_required()
@limiter.limit("15 per hour")
def auth_change_password():
    identity = get_jwt_identity() or ""
    user = User.query.filter_by(username=identity).first()
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    data = request.get_json(silent=True) or {}
    old_password = data.get("old_password", "")
    new_password = data.get("new_password", "")

    if not old_password or not new_password:
        return jsonify({"error": "Mevcut şifre ve yeni şifre zorunludur"}), 400

    if not check_password_hash(user.password_hash, old_password):
        _write_audit_event(
            event_type="auth_change_password_failed_wrong_current",
            identity=identity,
            detail={"reason": "invalid_current_password"},
            status_code=400,
        )
        return jsonify({"error": "Mevcut şifreniz hatalı"}), 400

    if not _is_strong_password(new_password):
        return (
            jsonify(
                {
                    "error": "Yeni şifre en az 10 karakter olmalı; büyük harf, küçük harf ve rakam içermelidir"
                }
            ),
            400,
        )

    if check_password_hash(user.password_hash, new_password):
        return jsonify({"error": "Yeni şifre mevcut şifreyle aynı olamaz"}), 400

    user.password_hash = generate_password_hash(new_password)
    # Older tokens stop working anyway; the list of open sessions should say so too
    current = _current_session_id()
    _close_sessions(user.id, keep=current)
    db.session.commit()

    _write_audit_event(
        event_type="auth_change_password_success",
        identity=identity,
        detail={"user_id": user.id},
        status_code=200,
    )
    # Older tokens are now invalid; hand the current session a fresh one.
    return (
        jsonify(
            {
                "message": "Şifreniz başarıyla güncellendi",
                "access_token": _issue_token(user, session_id=current),
            }
        ),
        200,
    )


@auth_bp.route("/auth/update-profile", methods=["PUT"])
@jwt_required()
@limiter.limit("20 per hour")
def auth_update_profile():
    identity = get_jwt_identity() or ""
    user = User.query.filter_by(username=identity).first()
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    data = request.get_json(silent=True) or {}
    # The e-mail identifies the account, so changing it needs the password too
    if not check_password_hash(user.password_hash, str(data.get("password", ""))):
        return jsonify({"error": "Şifreniz hatalı"}), 400
    new_email = _sanitize(data.get("email", "")).strip().lower()

    if not new_email or not _is_valid_email(new_email):
        return jsonify({"error": "Geçerli bir e-posta adresi giriniz"}), 400

    existing = User.query.filter(User.email == new_email, User.id != user.id).first()
    if existing:
        return (
            jsonify(
                {
                    "error": "Bu e-posta adresi başka bir kullanıcı tarafından kullanılıyor"
                }
            ),
            409,
        )

    user.email = new_email
    db.session.commit()

    _write_audit_event(
        event_type="auth_update_profile_success",
        identity=identity,
        detail={"new_email": new_email},
        status_code=200,
    )
    return jsonify({"message": "Profil bilgileri güncellendi", "email": new_email}), 200


USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9._-]{3,30}$")
# Date of the privacy notice in frontend/src/components/PrivacyNotice.tsx; change both together
PRIVACY_NOTICE_VERSION = "2026-12-22"


def _iso(value):
    return value.isoformat() if value else None


@auth_bp.route("/auth/my-data")
@jwt_required()
@limiter.limit("20 per hour")
def auth_my_data():
    """KVKK article 11: everything stored about the person, in one file."""
    user = _resolve_user(get_jwt_identity())
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404
    applications = (
        Application.query.filter_by(analyst_id=user.id)
        .order_by(Application.created_at)
        .all()
    )
    return jsonify(
        {
            "generated_at": utcnow().isoformat(),
            "account": {
                "username": user.username,
                "email": user.email,
                "role": user.role,
                "created_at": _iso(user.created_at),
                "last_login": _iso(user.last_login),
                "privacy_notice_version": user.privacy_notice_version,
                "privacy_notice_accepted_at": _iso(user.privacy_notice_accepted_at),
            },
            "applications": [
                {
                    "id": a.id,
                    "created_at": _iso(a.created_at),
                    "applicant_name": a.applicant_name,
                    "currency": a.currency or "USD",
                    "person_age": a.person_age,
                    "person_income": entered_amount(a, "person_income"),
                    "person_emp_length": a.person_emp_length,
                    "person_home_ownership": a.person_home_ownership,
                    "loan_amnt": entered_amount(a, "loan_amnt"),
                    "loan_intent": a.loan_intent,
                    "cb_person_cred_hist_length": a.cb_person_cred_hist_length,
                    "cb_person_default_on_file": a.cb_person_default_on_file,
                    "decision": a.decision,
                    "risk": a.rejection_probability,
                }
                for a in applications
            ],
        }
    )


@auth_bp.route("/auth/account", methods=["DELETE"])
@jwt_required()
@limiter.limit("5 per hour")
def auth_delete_account():
    """KVKK article 7: the person deletes the account and the applications in it.

    Only applicants can do this; staff accounts are closed by an admin, so that the
    record of decisions they made stays intact.
    """
    identity = get_jwt_identity() or ""
    user = _resolve_user(identity)
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404
    data = request.get_json(silent=True) or {}
    if not check_password_hash(user.password_hash, str(data.get("password", ""))):
        return jsonify({"error": "Şifreniz hatalı"}), 400
    if user.role != "analyst":
        return (
            jsonify(
                {
                    "error": "Banka çalışanı hesapları buradan silinemez; bir yöneticiye başvurun"
                }
            ),
            403,
        )

    ids = [a.id for a in Application.query.filter_by(analyst_id=user.id).all()]
    if ids:
        ManualOverride.query.filter(ManualOverride.application_id.in_(ids)).delete(
            synchronize_session=False
        )
        CustomerAppeal.query.filter(CustomerAppeal.application_id.in_(ids)).delete(
            synchronize_session=False
        )
        AuditLog.query.filter(AuditLog.application_id.in_(ids)).update(
            {"application_id": None}, synchronize_session=False
        )
        Application.query.filter(Application.id.in_(ids)).delete(
            synchronize_session=False
        )
    # The security log keeps what happened, but no longer who it was
    AuditLog.query.filter_by(user_id=user.id).update(
        {"user_id": None, "event_detail": "{}", "ip_address": None, "user_agent": None},
        synchronize_session=False,
    )
    UserSession.query.filter_by(user_id=user.id).delete(synchronize_session=False)
    db.session.delete(user)
    db.session.commit()
    _write_audit_event(
        event_type="auth_account_deleted", detail={"applications": len(ids)}
    )
    return jsonify({"message": "Hesabınız ve başvurularınız silindi"})


@auth_bp.route("/auth/change-username", methods=["POST"])
@jwt_required()
@limiter.limit("10 per hour")
def auth_change_username():
    """Renames the account. Applications and audit entries follow the user id, not the name."""
    identity = get_jwt_identity() or ""
    user = _resolve_user(identity)
    if not user:
        return jsonify({"error": "Kullanıcı bulunamadı"}), 404

    data = request.get_json(silent=True) or {}
    new_username = str(data.get("new_username", "")).strip()
    if not check_password_hash(user.password_hash, str(data.get("password", ""))):
        _write_audit_event(
            event_type="auth_change_username_failed_wrong_password",
            identity=identity,
            status_code=400,
        )
        return jsonify({"error": "Şifreniz hatalı"}), 400
    if not USERNAME_PATTERN.match(new_username):
        return (
            jsonify(
                {
                    "error": "Kullanıcı adı 3-30 karakter olmalı; yalnızca harf, rakam, nokta, tire ve alt çizgi içerebilir"
                }
            ),
            400,
        )
    if new_username == user.username:
        return jsonify({"error": "Yeni kullanıcı adı mevcut adla aynı"}), 400
    taken = User.query.filter(
        db.func.lower(User.username) == new_username.lower(), User.id != user.id
    ).first()
    if taken:
        return jsonify({"error": "Bu kullanıcı adı alınmış"}), 409

    old_username = user.username
    user.username = new_username
    db.session.commit()
    _write_audit_event(
        event_type="auth_change_username_success",
        identity=new_username,
        detail={"old_username": old_username, "new_username": new_username},
    )
    # The token names the user, so the session needs a new one
    return jsonify(
        {
            "message": "Kullanıcı adınız güncellendi",
            "username": new_username,
            "access_token": _issue_token(user, session_id=_current_session_id()),
        }
    )


# ---------------------------------------------------------------------------
# BANK OFFERS endpoint (/api/v2/bank-offers)
# ---------------------------------------------------------------------------
@credit_bp.route("/api/v2/bank-offers", methods=["POST"])
@jwt_required()
@limiter.limit("60 per hour")
def bank_offers():
    """Instalments of a lira loan at the rates the banks publish, taxes included."""
    from app.services import bank_rates

    data = request.get_json(silent=True) or {}
    try:
        amount = float(data.get("amount"))
        term = int(data.get("term_months") or 12)
    except (ValueError, TypeError, OverflowError):
        return jsonify({"error": "Lütfen geçerli bir kredi tutarı ve vade girin."}), 400
    if not bank_rates.MIN_AMOUNT <= amount <= bank_rates.MAX_AMOUNT:
        return (
            jsonify(
                {"error": "Kredi tutarı 1.000 TL ile 10.000.000 TL arasında olmalıdır."}
            ),
            400,
        )
    if term not in bank_rates.TERMS:
        return jsonify({"error": "Vade 6, 12, 18, 24 veya 36 ay olabilir."}), 400
    if term > bank_rates.max_term(amount):
        return (
            jsonify(
                {
                    "error": "250.000 TL üzerindeki ihtiyaç kredilerinde vade en fazla 24 ay olabilir."
                }
            ),
            400,
        )
    return jsonify(bank_rates.bank_offers(amount, term))


# ---------------------------------------------------------------------------
# SIMULATED CUSTOMER LOOKUP (/customer/<tckn>): returns a held-out dataset record
# ---------------------------------------------------------------------------
@credit_bp.route("/customer/<tckn>", methods=["GET"])
@limiter.limit("50 per hour")
@jwt_required()
def get_customer_by_tckn(tckn):
    if not tckn or len(tckn) != 11 or not tckn.isdigit():
        return jsonify({"error": "Geçersiz TCKN. 11 haneli rakam giriniz."}), 400

    from app.services.mining_service import find_demo_customer

    return jsonify(find_demo_customer(tckn))


@credit_bp.route("/api/v2/batch-evaluate", methods=["POST"])
@jwt_required()
@require_roles("manager", "admin")
@limiter.limit("30 per hour")
def batch_evaluate():
    """Score many applications from CSV text. Nothing is stored."""
    if PRIMARY_MODEL is None:
        return jsonify({"error": "Model not loaded"}), 503
    from app.services.batch_service import (
        BatchError,
        evaluate_batch,
        read_rows,
        sample_rows,
    )

    data = request.get_json(silent=True) or {}
    try:
        rows = (
            sample_rows() if data.get("sample") is True else read_rows(data.get("csv"))
        )
        result = evaluate_batch(
            rows, _parse_application, PRIMARY_MODEL, PRIMARY_THRESHOLD
        )
    except BatchError as exc:
        return jsonify({"error": str(exc)}), 400
    _write_audit_event(
        event_type="batch_evaluated",
        identity=get_jwt_identity(),
        detail={"evaluated": result["evaluated"], "skipped": result["skipped"]},
        status_code=200,
    )
    return jsonify(result)


@dashboard_bp.route("/api/v2/data-mining/report")
@jwt_required()
@require_roles("manager", "admin")
def data_mining_report():
    """Precomputed data mining results, see build_mining_report.py."""
    from app.services.mining_service import load_report

    try:
        return jsonify(load_report())
    except FileNotFoundError:
        return jsonify({"error": "Veri madenciliği raporu henüz oluşturulmamış."}), 404


# ---------------------------------------------------------------------------
# PREDICTION endpoint  (/degerlendir)
# ---------------------------------------------------------------------------

REQUIRED_FIELDS = [
    "person_age",
    "person_income",
    "person_emp_length",
    "loan_amnt",
    "loan_int_rate",
    "cb_person_cred_hist_length",
    "person_home_ownership",
    "loan_intent",
    "loan_grade",
    "cb_person_default_on_file",
]


class InvalidApplication(ValueError):
    """Input that cannot be evaluated; the message is shown to the user."""

    def __init__(self, message: str, missing: list | None = None):
        super().__init__(message)
        self.missing = missing or []


def _parse_application(data: dict) -> dict:
    """Validate one application and return the model's input fields, amounts in dollars."""
    currency = find_currency(data.get("currency"))
    if currency is None:
        raise InvalidApplication("Para birimi TL veya dolar olmalıdır.")

    # Validate required fields
    missing = [f for f in REQUIRED_FIELDS if f not in data]
    if missing:
        raise InvalidApplication("Lütfen tüm alanları doldurun.", missing)

    # Input validation / sanitisation
    try:
        person_age = int(data["person_age"])
        person_income = float(data["person_income"])
        loan_amnt = float(data["loan_amnt"])
        loan_int_rate = float(data["loan_int_rate"])
        cb_cred_hist = int(data["cb_person_cred_hist_length"])
        person_emp_length = int(data["person_emp_length"])
    except (ValueError, TypeError, OverflowError):
        raise InvalidApplication(
            "Yaş, gelir, tutar ve süre alanlarına yalnızca sayı girin."
        )

    if not (18 <= person_age <= 100):
        raise InvalidApplication("Yaş 18 ile 100 arasında olmalıdır.")
    if not (0 < person_income <= currency.max_income):
        raise InvalidApplication(
            f"Yıllık gelir 0'dan büyük ve en fazla {currency.format(currency.max_income)} olmalıdır."
        )
    if not (currency.min_loan <= loan_amnt <= currency.max_loan):
        raise InvalidApplication(
            f"Kredi tutarı {currency.format(currency.min_loan)} ile {currency.format(currency.max_loan)} arasında olmalıdır."
        )
    if not (0 < loan_int_rate <= 100):
        raise InvalidApplication("Faiz oranı 0'dan büyük ve en fazla 100 olmalıdır.")
    if not (0 <= person_emp_length <= 60):
        raise InvalidApplication("Çalışma süresi 0 ile 60 yıl arasında olmalıdır.")
    if not (0 <= cb_cred_hist <= 60):
        raise InvalidApplication("Kredi geçmişi 0 ile 60 yıl arasında olmalıdır.")
    # Derived on the server: a client-supplied ratio could contradict amount and income.
    if loan_amnt > person_income:
        raise InvalidApplication("Kredi tutarı yıllık gelirden yüksek olamaz.")
    loan_percent_income = _loan_to_income(loan_amnt, person_income)

    home_ownership = _sanitize(data.get("person_home_ownership", "")).upper()
    loan_intent = _sanitize(data.get("loan_intent", "")).upper()
    loan_grade = _sanitize(data.get("loan_grade", "")).upper()
    default_on_file = _sanitize(data.get("cb_person_default_on_file", "N")).upper()

    valid_home_ownership = {"RENT", "OWN", "MORTGAGE", "OTHER"}
    valid_loan_intent = {
        "PERSONAL",
        "EDUCATION",
        "MEDICAL",
        "VENTURE",
        "HOMEIMPROVEMENT",
        "DEBTCONSOLIDATION",
    }
    valid_loan_grade = {"A", "B", "C", "D", "E", "F", "G"}
    valid_default_on_file = {"Y", "N"}

    if home_ownership not in valid_home_ownership:
        raise InvalidApplication("Lütfen ev durumunu listeden seçin.")
    if loan_intent not in valid_loan_intent:
        raise InvalidApplication("Lütfen kredi amacını listeden seçin.")
    if loan_grade not in valid_loan_grade:
        raise InvalidApplication("Kredi notu A ile G arasında olmalıdır.")
    if default_on_file not in valid_default_on_file:
        raise InvalidApplication("Lütfen ödenmemiş borç sorusunu yanıtlayın.")

    return {
        "person_age": person_age,
        "person_income": currency.to_model(person_income),
        "person_emp_length": person_emp_length,
        "loan_amnt": currency.to_model(loan_amnt),
        "loan_int_rate": loan_int_rate,
        "loan_percent_income": loan_percent_income,
        "cb_person_cred_hist_length": cb_cred_hist,
        "person_home_ownership": home_ownership,
        "loan_intent": loan_intent,
        "loan_grade": loan_grade,
        "cb_person_default_on_file": default_on_file,
    }


def _save_application(
    identity, feature_row: dict, data: dict, route_key: str, **decision_fields
) -> int:
    """Persist one evaluated application and return its id."""
    user = _resolve_user(identity)
    now = utcnow()
    currency = find_currency(data.get("currency"))
    record = Application(
        currency=currency.code,
        currency_rate=currency.rate,
        **feature_row,
        **decision_fields,
        risk_score=float(decision_fields["rejection_probability"]),
        analyst_id=user.id if user else None,
        applicant_id=route_key[:50],
        applicant_name=_sanitize(
            data.get("applicant_name")
            or data.get("customer_id")
            or f"Başvuru #{str(uuid.uuid4())[:8]}",
            200,
        ),
        ip_address=request.remote_addr,
        user_agent=request.user_agent.string[:255] if request.user_agent else None,
        application_date=now,
        created_at=now,
        decision_timestamp=now,
    )
    db.session.add(record)
    db.session.commit()
    return record.id


@credit_bp.route("/degerlendir", methods=["POST"])
@jwt_required()
@limiter.limit("100 per hour")
def predict():
    if PRIMARY_MODEL is None:
        return jsonify({"error": "Model not loaded"}), 503

    t0 = time.time()
    identity = get_jwt_identity()
    data = request.get_json(silent=True) or {}

    try:
        feature_row = _parse_application(data)
    except InvalidApplication as exc:
        body = {"error": str(exc)}
        if exc.missing:
            body["missing_fields"] = exc.missing
        return jsonify(body), 400

    # --- FRAUD DETECTION & MOCK API LAYER ---
    route_key = str(data.get("customer_id") or uuid.uuid4())

    from app.services.fraud_service import FraudService

    fraud_analysis = FraudService.evaluate(feature_row)

    if fraud_analysis["is_fraud"]:
        # Log the fraud attempt
        logger.warning(
            f"Fraud detected! Score: {fraud_analysis['score']}. Reasons: {fraud_analysis['reasons']}"
        )

        # Stored like any other decision so that history, statistics and audits include it.
        application_id = _save_application(
            identity,
            feature_row,
            data,
            route_key,
            decision="REDDEDİLDİ",
            approval_probability=0.0,
            rejection_probability=1.0,
            threshold_used=PRIMARY_THRESHOLD,
            model_version=FRAUD_FILTER_VERSION,
            adverse_action_reasons=fraud_analysis["reasons"],
        )
        _write_audit_event(
            event_type="prediction_fraud_blocked",
            identity=identity,
            application_id=application_id,
            detail={
                "score": fraud_analysis["score"],
                "reasons": fraud_analysis["reasons"],
            },
            status_code=200,
            response_time_ms=(time.time() - t0) * 1000.0,
        )
        _stats["total"] += 1
        _stats["rejected"] += 1
        notice = _adverse_action_notice(feature_row, [])
        notice["reasons"] = fraud_analysis["reasons"][:5]

        return jsonify(
            {
                "tahmin": "REDDEDİLDİ",
                "decision": "Rejected",
                "risk_score": 1.0,
                "onay_olasiligi": 0.0,
                "red_olasiligi": 1.0,
                "threshold": PRIMARY_THRESHOLD,
                "model_version": FRAUD_FILTER_VERSION,
                "model_routing": {"mode": "fraud_blocked", "model_used": "none"},
                "application_id": application_id,
                "basvuru_id": application_id,
                "fraud_analysis": fraud_analysis,
                "summary": FRAUD_SUMMARY,
                "reasons": [
                    {"text": r, "effect": "olumsuz"} for r in fraud_analysis["reasons"]
                ],
                "adverse_action_notice": notice,
                "adverse_action": notice,
                "aciklamalar": [
                    {"ozellik": "Fraud Detection", "etki_orani": 100.0, "mesaj": r}
                    for r in fraud_analysis["reasons"]
                ],
            }
        )

    # --- ML PREDICTION LAYER ---
    df = pd.DataFrame([feature_row])

    from app.utils.data_utils import engineer_features

    df = engineer_features(df)

    result = router.route(df, route_key=route_key)

    # SHAP explanation
    active_model = (
        CANARY_MODEL
        if result.get("model_routing", {}).get("model_used") == "canary"
        and CANARY_MODEL
        else PRIMARY_MODEL
    )
    shap_features = _shap_top_features(active_model, df)

    application_id = _save_application(
        identity,
        feature_row,
        data,
        route_key,
        decision=result["tahmin"],
        approval_probability=result["onay_olasiligi"],
        rejection_probability=result["red_olasiligi"],
        threshold_used=result["threshold"],
        model_version=result["model_version"],
        shap_values=shap_features,
    )

    _write_audit_event(
        event_type="prediction_created",
        identity=identity,
        application_id=application_id,
        detail={
            "decision": result["tahmin"],
            "model_version": result.get("model_version"),
            "routing": result.get("model_routing", {}),
        },
        status_code=200,
        response_time_ms=(time.time() - t0) * 1000.0,
    )

    # Update stats
    _stats["total"] += 1
    if result["tahmin"] == "ONAYLANDI":
        _stats["approved"] += 1
    else:
        _stats["rejected"] += 1

    if PROM_AVAILABLE:
        try:
            _prom_requests.labels(endpoint="/degerlendir").inc()
            _prom_latency.labels(endpoint="/degerlendir").observe(time.time() - t0)
            _prom_daily_apps.inc()
        except Exception:
            pass

    response = {
        "tahmin": result["tahmin"],
        "decision": "Approved" if result["tahmin"] == "ONAYLANDI" else "Rejected",
        "risk_score": float(result["red_olasiligi"]),
        "onay_olasiligi": result["onay_olasiligi"],
        "red_olasiligi": result["red_olasiligi"],
        "threshold": result["threshold"],
        "model_version": result["model_version"],
        "model_routing": result.get("model_routing"),
        "application_id": application_id,
        "basvuru_id": application_id,
        "timestamp": utcnow().isoformat(),
        "fraud_analysis": fraud_analysis,
        "summary": decision_summary(
            result["tahmin"] == "ONAYLANDI",
            result["red_olasiligi"],
            result["threshold"],
        ),
        "borderline": is_borderline(result["red_olasiligi"], result["threshold"]),
        "reasons": describe_factors(feature_row, shap_features),
    }

    # Lira loans: the instalment the person would really pay, which the model cannot see
    currency = find_currency(data.get("currency"))
    if currency is not None and currency.code == "TRY":
        from app.services.bank_rates import payment_burden

        burden = payment_burden(
            float(feature_row["loan_amnt"]) * currency.rate,
            float(feature_row["person_income"]) * currency.rate,
        )
        if burden:
            response["payment_burden"] = burden

    if shap_features:
        response["shap_top_features"] = shap_features
        response["explanation_method"] = _explanation_method(shap_features)

    if result["tahmin"] in {"REDDEDİLDİ", "REDDEDILDI"}:
        notice = _adverse_action_notice(feature_row, shap_features)
        response["adverse_action_notice"] = notice
        response["adverse_action"] = notice

    return jsonify(response)


# ---------------------------------------------------------------------------
# EXPLANATION endpoint  (/explain/<id>)
# ---------------------------------------------------------------------------


@credit_bp.route("/explain/<int:application_id>")
@jwt_required()
def explain(application_id: int):
    user = _resolve_user(get_jwt_identity())
    app_record = _visible_applications(user).filter_by(id=application_id).first()
    if not app_record:
        return jsonify({"error": "Application not found"}), 404

    response = {
        "application_id": application_id,
        "decision": app_record.decision,
        "approval_probability": app_record.approval_probability,
        "rejection_probability": app_record.rejection_probability,
        "threshold": app_record.threshold_used,
        "model_version": app_record.model_version,
        "is_overridden": app_record.is_overridden,
        "final_decision": app_record.final_decision or app_record.decision,
        "timestamp": (
            app_record.decision_timestamp.isoformat()
            if app_record.decision_timestamp
            else None
        ),
    }

    shap_source = app_record.shap_values or []
    if app_record.adverse_action_reasons:
        response["adverse_action_reasons"] = app_record.adverse_action_reasons
    if not shap_source and app_record.model_version != FRAUD_FILTER_VERSION:
        fallback_row = {
            "person_age": app_record.person_age,
            "person_income": app_record.person_income,
            "person_emp_length": app_record.person_emp_length,
            "loan_amnt": app_record.loan_amnt,
            "loan_percent_income": app_record.loan_percent_income,
            "cb_person_cred_hist_length": app_record.cb_person_cred_hist_length,
            "cb_person_default_on_file": app_record.cb_person_default_on_file,
        }
        shap_source = _heuristic_top_features(fallback_row, top_n=5)

    if shap_source:
        response["shap_top_features"] = shap_source
        response["explanation_method"] = _explanation_method(shap_source)
        response["shap_values"] = {
            "top_features": [
                {
                    "feature": f.get("feature", ""),
                    "contribution": f.get("contribution", 0.0),
                }
                for f in shap_source
            ]
        }
        # Format expected by the frontend showFeatureImportance()
        response["shap_features"] = [
            {
                "feature": f.get("feature", ""),
                "shap_value": f.get("contribution", 0.0),
                "importance": abs(f.get("contribution", 0.0)),
                "impact": (
                    "Pozitif"
                    if f.get("contribution", 0.0) > 0
                    else ("Negatif" if f.get("contribution", 0.0) < 0 else "Nötr")
                ),
            }
            for f in shap_source
        ]

    return jsonify(response)


# ---------------------------------------------------------------------------
# STATISTICS endpoint  (/istatistik)
# ---------------------------------------------------------------------------


@dashboard_bp.route("/istatistik")
@jwt_required()
@require_roles("analyst", "manager", "admin")
def statistics():
    visible = _visible_applications(_resolve_user(get_jwt_identity()))
    try:
        total = visible.count()
        approved = visible.filter_by(decision="ONAYLANDI").count()
        rejected = visible.filter_by(decision="REDDEDİLDİ").count()
        overridden = visible.filter_by(is_overridden=True).count()
    except Exception:
        total = _stats["total"]
        approved = _stats["approved"]
        rejected = _stats["rejected"]
        overridden = _stats["overridden"]

    approval_rate = f"{(approved / total * 100):.1f}%" if total else "0.0%"
    override_rate = f"{(overridden / total * 100):.1f}%" if total else "0.0%"

    return jsonify(
        {
            "total_applications": total,
            "approved": approved,
            "rejected": rejected,
            "overridden": overridden,
            "model_info": {
                "model_tipi": PRIMARY_META.get("model", "unknown"),
                "threshold": PRIMARY_THRESHOLD,
                "version": PRIMARY_META.get("version", "unknown"),
                "auc": PRIMARY_META.get("metrics", {}).get("roc_auc"),
            },
            "application_stats": {
                "total": total,
                "approved": approved,
                "rejected": rejected,
                "overridden": overridden,
                "approval_rate": approval_rate,
                "override_rate": override_rate,
            },
            "model_routing": {
                "mode": router.mode,
                "canary_percent": router.canary_percent,
                "canary_loaded": CANARY_MODEL is not None,
                "counters": router._counters,
            },
            "timestamp": utcnow().isoformat(),
        }
    )


# ---------------------------------------------------------------------------
# MANUAL OVERRIDE endpoint  (/override)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# FRAUD STATS endpoint  (/api/v2/offers/fraud-stats)
# ---------------------------------------------------------------------------
@compliance_bp.route("/api/v2/offers/fraud-stats")
@jwt_required()
@require_roles("admin")
def fraud_stats():
    """How many applications the consistency rules stopped, and why."""
    from app.services.fraud_service import RULES, FraudService

    total = Application.query.count()
    blocked = (
        Application.query.filter_by(model_version=FRAUD_FILTER_VERSION)
        .order_by(Application.created_at.desc(), Application.id.desc())
        .all()
    )
    counts = dict.fromkeys(RULES, 0)
    for record in blocked:
        found = FraudService.evaluate(
            {
                "person_age": record.person_age,
                "person_emp_length": record.person_emp_length,
                "person_income": record.person_income,
                "loan_percent_income": _loan_to_income(
                    float(record.loan_amnt), float(record.person_income)
                ),
                "person_home_ownership": record.person_home_ownership,
            }
        )
        for rule in found["rules"]:
            counts[rule] += 1

    return jsonify(
        {
            "total_applications": total,
            "blocked": len(blocked),
            "blocked_rate": round(len(blocked) / total, 4) if total else 0.0,
            "rules": [
                {"code": code, "title": title, "count": counts[code]}
                for code, title in RULES.items()
            ],
            "recent": [
                {
                    "application_id": record.id,
                    "created_at": record.created_at.isoformat(),
                    "reasons": record.adverse_action_reasons or [],
                }
                for record in blocked[:5]
            ],
        }
    )


@compliance_bp.route("/override", methods=["POST"])
@jwt_required()
@require_roles("manager", "admin")
def manual_override():
    identity = get_jwt_identity()
    user = _resolve_user(identity)
    if not user:
        return jsonify({"error": "User not found"}), 404

    data = request.get_json(silent=True) or {}
    application_id = data.get("application_id")
    new_decision = str(data.get("new_decision") or "").upper()
    reason = _sanitize(data.get("reason", ""), 500)

    if not application_id:
        return jsonify({"error": "application_id required"}), 400
    if new_decision not in ("ONAYLANDI", "REDDEDİLDİ"):
        return jsonify({"error": "new_decision must be ONAYLANDI or REDDEDİLDİ"}), 400

    app_record = Application.query.get(application_id)
    if not app_record:
        return jsonify({"error": "Application not found"}), 404

    original = app_record.decision
    # Choosing the model's own decision confirms it instead of overriding it
    app_record.is_overridden = new_decision != original
    app_record.final_decision = new_decision
    app_record.review_notes = reason
    app_record.reviewed_by_user_id = user.id

    # One row per application: a later override replaces the earlier one, and every
    # change stays traceable in the audit log.
    override = ManualOverride.query.filter_by(application_id=app_record.id).first()
    previous = override.new_decision if override else original
    if override is None:
        override = ManualOverride(
            application_id=app_record.id, original_decision=original
        )
        db.session.add(override)
    override.user_id = user.id
    override.user_role = user.role
    override.new_decision = new_decision
    override.reason = "policy_exception_approved"
    override.reason_detail = reason or "Manual override by analyst"
    override.override_timestamp = utcnow()
    override.ip_address = request.remote_addr
    db.session.commit()
    if app_record.is_overridden:
        _stats["overridden"] += 1

    _write_audit_event(
        event_type=(
            "manual_override" if previous != new_decision else "decision_confirmed"
        ),
        identity=identity,
        application_id=application_id,
        detail={
            "original": original,
            "previous": previous,
            "new": new_decision,
            "reason": reason,
        },
        status_code=200,
    )

    return jsonify(
        {
            "message": "Override applied successfully",
            "application_id": application_id,
            "original_decision": original,
            "new_decision": new_decision,
            "override_by": identity,
        }
    )


# ---------------------------------------------------------------------------
# FAIRNESS DAILY endpoint  (/fairness/daily)
# ---------------------------------------------------------------------------


@compliance_bp.route("/fairness/daily")
@jwt_required()
@require_roles("manager", "admin")
def fairness_daily():
    """Return the fairness summary computed from the most recent decisions."""
    from app.services.fairness_service import FairnessService

    summary = FairnessService.summarize_applications()
    return jsonify(
        {
            "date": utcnow().date().isoformat(),
            "status": summary["status"],
            "sample_size": summary["sample_size"],
            "min_sample_size": FairnessService.MIN_SAMPLE_SIZE,
            "approval_rates": summary["approval_rates"],
            "disparate_impact_ratio": summary["di_ratio"],
            "passes_80_rule": summary["passes_80_rule"],
            "alert_triggered": summary["alert_triggered"],
            "alert_reason": "DI Ratio Alert" if summary["alert_triggered"] else "",
            "recommendation": summary["recommendation"],
        }
    )


# Removed database_models initialization

# NLP model auto-training moved inside create_app() to run within application context


# ---------------------------------------------------------------------------
# The interface is the Next.js app in frontend/; the API only points to its docs
# ---------------------------------------------------------------------------


@health_bp.route("/")
def index():
    return jsonify({"service": "FinWise API", "docs": "/apidocs", "health": "/health"})


# ---------------------------------------------------------------------------
# Error handlers (registered via create_app() → register_error_handlers)
# ---------------------------------------------------------------------------


# @jwt.unauthorized_loader
def jwt_missing_token(msg):
    return jsonify({"error": "Missing or invalid authorization header"}), 401


# @jwt.invalid_token_loader
def jwt_invalid_token(msg):
    return jsonify({"error": "Invalid token"}), 401


# @jwt.expired_token_loader
def jwt_expired_token(jwt_header, jwt_payload):
    return jsonify({"error": "Token expired"}), 401


# @jwt.revoked_token_loader
def jwt_revoked_token(jwt_header, jwt_payload):
    return jsonify({"error": "Token revoked"}), 401


# @app.before_request
def add_request_context():
    setattr(request, "_request_start_ts", time.time())
    setattr(
        request, "_request_id", request.headers.get("X-Request-ID") or str(uuid.uuid4())
    )

    lower_path = request.path.lower()
    restricted_exts = (
        ".py",
        ".env",
        ".git",
        ".db",
        ".joblib",
        ".sqlite",
        ".log",
        ".ini",
        ".yaml",
        ".yml",
    )
    if any(
        lower_path.endswith(ext) or (ext + "/" in lower_path) for ext in restricted_exts
    ):
        return jsonify({"error": "Access to requested resource is forbidden"}), 403

    if ENFORCE_JSON_REQUESTS and request.method in {"POST", "PUT", "PATCH"}:
        enforce_paths = (
            request.path.startswith("/api/")
            or request.path.startswith("/auth/")
            or request.path in {"/degerlendir", "/override"}
        )
        if enforce_paths and not request.is_json:
            return jsonify({"error": "Content-Type must be application/json"}), 415


# @app.after_request
def apply_response_hardening(resp):
    if SECURITY_HEADERS_ENABLED:
        resp.headers["X-Request-ID"] = getattr(request, "_request_id", "")
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        resp.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        resp.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        resp.headers["Cross-Origin-Resource-Policy"] = "cross-origin"
        csp_default = (
            "default-src 'self' https: data: blob: 'unsafe-inline' 'unsafe-eval'"
        )
        resp.headers["Content-Security-Policy"] = os.getenv(
            "CONTENT_SECURITY_POLICY", csp_default
        )
        if IS_PRODUCTION:
            resp.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )

    if request.path.startswith("/auth/"):
        resp.headers["Cache-Control"] = "no-store"

    elapsed_ms = (
        time.time() - getattr(request, "_request_start_ts", time.time())
    ) * 1000.0
    if request.path.startswith("/api/") or request.path in {
        "/degerlendir",
        "/override",
    }:
        logger.info(
            "request id=%s method=%s path=%s status=%s latency_ms=%.2f ip=%s",
            getattr(request, "_request_id", "-"),
            request.method,
            request.path,
            resp.status_code,
            elapsed_ms,
            request.remote_addr,
        )

    return resp


_WEEKDAYS_TR = ("Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz")


@dashboard_bp.route("/api/dashboard-stats")
@jwt_required()
def dashboard_stats():
    user = _resolve_user(get_jwt_identity())
    visible = _visible_applications(user)
    final = db.func.coalesce(Application.final_decision, Application.decision)

    total_apps = visible.count()
    approved_apps = visible.filter(final == "ONAYLANDI").count()
    rejected_apps = visible.filter(final == "REDDEDİLDİ").count()
    pending_apps = total_apps - (approved_apps + rejected_apps)

    approval_rate = (approved_apps / total_apps * 100) if total_apps > 0 else 0.0

    total_volume = format_totals(
        visible.filter(final == "ONAYLANDI")
        .with_entities(
            Application.currency,
            db.func.sum(Application.loan_amnt),
            Application.currency_rate,
        )
        .group_by(Application.currency, Application.currency_rate)
    )

    # None when there is not enough data; never substitute a made-up score.
    di_score = _current_di_ratio()

    last_days = [utcnow().date() - timedelta(days=n) for n in range(6, -1, -1)]
    since = datetime.combine(last_days[0], datetime.min.time())
    per_day = Counter_(
        created.date()
        for (created,) in visible.filter(Application.created_at >= since).with_entities(
            Application.created_at
        )
    )

    # Fetch recent evaluations (applications) instead of audit logs
    recent_apps = visible.order_by(Application.created_at.desc()).limit(5).all()
    logs_data = []
    for app_record in recent_apps:
        score = (
            app_record.risk_score
            if app_record.risk_score is not None
            else app_record.rejection_probability
        )
        logs_data.append(
            {
                "id": app_record.id,
                "timestamp": (
                    app_record.created_at.strftime("%Y-%m-%d %H:%M")
                    if app_record.created_at
                    else ""
                ),
                "action": "Değerlendirme",
                "decision": app_record.final_decision
                or app_record.decision
                or "BİLİNMİYOR",
                "risk_score": round(score, 2) if score is not None else "-",
                "applicant_name": app_record.applicant_name
                or f"Müşteri #{app_record.id}",
            }
        )

    return jsonify(
        {
            "total_applications": total_apps,
            "approval_rate": round(approval_rate),
            "total_volume": total_volume,
            "di_score": di_score,
            "recent_logs": logs_data,
            "chart_data": {
                "trend": {
                    "labels": [_WEEKDAYS_TR[day.weekday()] for day in last_days],
                    "data": [per_day.get(day, 0) for day in last_days],
                },
                "decisions": {
                    "approved": approved_apps,
                    "rejected": rejected_apps,
                    "pending": max(0, pending_apps),
                },
            },
        }
    )


@dashboard_bp.route("/api/v2/monitoring/drift", methods=["GET"])
@jwt_required()
@require_roles("manager", "admin")
def get_model_drift():
    """Returns population stability index (PSI) and feature-level drift metrics."""
    from app.services.drift_service import DriftService

    try:
        sample_window = request.args.get("window", default=500, type=int)
        sample_window = max(1, min(sample_window, 5000))
        analysis = DriftService.analyze_drift(sample_window=sample_window)
        return jsonify(analysis), 200
    except Exception as exc:
        logger.exception("Error in /api/v2/monitoring/drift: %s", exc)
        return jsonify({"error": "Failed to compute drift analysis"}), 500


@dashboard_bp.route("/api/v2/monitoring/drift/recalculate", methods=["POST"])
@jwt_required()
@require_roles("manager", "admin")
def recalculate_model_drift():
    """Forces fresh re-computation of drift analysis."""
    from app.services.drift_service import DriftService

    try:
        analysis = DriftService.analyze_drift(sample_window=500)
        return (
            jsonify(
                {"message": "Drift metrics recalculated successfully", "data": analysis}
            ),
            200,
        )
    except Exception as exc:
        logger.exception("Error in recalculate_model_drift: %s", exc)
        return jsonify({"error": "Failed to recalculate drift"}), 500


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


# ============================================================================
# MOVED FROM main.py
# ============================================================================


@credit_bp.route("/model-info")
@jwt_required()
def get_model_info():
    """Model metadata endpoint"""
    try:
        from app.ml.model_constants import PRODUCTION_META_PATH
        import json

        meta = {}
        if os.path.exists(PRODUCTION_META_PATH):
            with open(PRODUCTION_META_PATH, "r") as f:
                meta = json.load(f)

        return jsonify(
            {
                "status": "ok",
                "model_name": meta.get("model", "FinWise Production Model"),
                "version": meta.get("version", "unknown"),
                "trained_at": meta.get("created_at", "unknown"),
                "metrics": meta.get("metrics", {}),
            }
        )
    except Exception:
        logger.exception("Model info could not be read")
        return jsonify({"error": "Model info unavailable"}), 500


@credit_bp.route("/admin/reload-model", methods=["POST"])
@jwt_required()
@require_roles("admin")
def reload_model_admin():
    """Reload model from disk (admin only)."""
    try:
        global PRIMARY_MODEL, PRIMARY_META, PRIMARY_THRESHOLD

        if os.path.exists(PRODUCTION_MODEL_PATH):
            # Load everything first so a failure leaves the current model untouched.
            model = joblib.load(PRODUCTION_MODEL_PATH)
            meta = _load_meta_safe(PRODUCTION_META_PATH)
            threshold = _load_threshold_safe(
                PRODUCTION_THRESHOLD_PATH, float(meta.get("threshold", 0.5))
            )
            PRIMARY_MODEL, PRIMARY_META, PRIMARY_THRESHOLD = model, meta, threshold
            return jsonify({"status": "Model reloaded successfully"})
        return jsonify({"error": "Model file not found"}), 404
    except Exception:
        logger.exception("Model reload failed")
        return jsonify({"error": "Model reload failed"}), 500


_app_configured = False


def create_app(app_instance=None):
    """
    Application factory that configures the Flask app with all extensions,
    error handlers, JWT callbacks, blueprints, and database initialization.

    If app_instance is None, uses the module-level ``app`` object.
    """
    global _app_configured
    _app = app_instance or app

    if _app_configured:
        return _app

    validate_config()

    # --- Core Config ---
    _app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
        "DATABASE_URL", "sqlite:///finwise_credit.db"
    )
    _app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    _app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "pool_pre_ping": True,
        "pool_recycle": int(os.getenv("DB_POOL_RECYCLE_SEC", "1800")),
    }
    _app.config["JWT_SECRET_KEY"] = os.environ["JWT_SECRET_KEY"].strip()
    _app.config["JWT_ACCESS_TOKEN_EXPIRES"] = timedelta(
        seconds=int(os.getenv("JWT_ACCESS_TOKEN_EXPIRES", "43200") or 43200)
    )
    _app.config["MAX_CONTENT_LENGTH"] = int(
        os.getenv("MAX_CONTENT_LENGTH", "1048576") or 1048576
    )
    _app.config["SECRET_KEY"] = os.environ["SECRET_KEY"].strip()
    _app.config["SWAGGER"] = {
        "title": "FinWise ML Platform API",
        "uiversion": 3,
    }

    # --- Extensions ---
    limiter.init_app(_app)
    db.init_app(_app)
    jwt = JWTManager(_app)
    Swagger(_app)

    # --- JWT Error Callbacks ---
    jwt.unauthorized_loader(jwt_missing_token)
    jwt.invalid_token_loader(jwt_invalid_token)
    jwt.expired_token_loader(jwt_expired_token)
    jwt.token_in_blocklist_loader(_is_token_revoked)
    jwt.revoked_token_loader(jwt_revoked_token)

    # --- Request Hooks ---
    _app.before_request(add_request_context)
    _app.after_request(apply_response_hardening)

    # --- Error Handlers (from app/utils/error_handlers.py) ---
    from app.utils.error_handlers import register_error_handlers

    register_error_handlers(_app)

    # --- Register Blueprints ---
    _app.register_blueprint(auth_bp)
    _app.register_blueprint(credit_bp)
    _app.register_blueprint(dashboard_bp)
    _app.register_blueprint(compliance_bp)
    _app.register_blueprint(health_bp)

    # --- Database Init ---
    with _app.app_context():
        # In production the schema is managed by Alembic (alembic upgrade head).
        if not IS_PRODUCTION:
            db.create_all()
        try:
            inspector = sa_inspect(db.engine)
            existing = set(inspector.get_table_names())
            required = {"users", "applications", "manual_overrides", "audit_logs"}
            if not required.issubset(existing):
                logger.warning(
                    "Missing required tables in DB! Expected %s, found %s",
                    required,
                    existing,
                )

            # Ensure audit_logs has all required columns in SQLite
            if "audit_logs" in existing:
                col_names = {c["name"] for c in inspector.get_columns("audit_logs")}
                missing_cols = [
                    ("action", "VARCHAR(100)"),
                    ("entity_type", "VARCHAR(50)"),
                    ("entity_id", "INTEGER"),
                    ("changes", "TEXT"),
                    ("old_value", "TEXT"),
                    ("new_value", "TEXT"),
                    ("reason", "TEXT"),
                ]
                from sqlalchemy import text

                with db.engine.connect() as conn:
                    for col, col_type in missing_cols:
                        if col not in col_names:
                            conn.execute(
                                text(
                                    f"ALTER TABLE audit_logs ADD COLUMN {col} {col_type}"
                                )
                            )
                    conn.commit()

            # Local databases created before the privacy notice
            if "users" in existing and not IS_PRODUCTION:
                col_names = {c["name"] for c in inspector.get_columns("users")}
                with db.engine.connect() as conn:
                    for col, col_type in (
                        ("privacy_notice_version", "VARCHAR(20)"),
                        ("privacy_notice_accepted_at", "DATETIME"),
                        ("totp_secret", "VARCHAR(255)"),
                        ("totp_pending_secret", "VARCHAR(255)"),
                        ("totp_enabled_at", "DATETIME"),
                        ("totp_last_step", "INTEGER"),
                        ("recovery_codes", "JSON"),
                    ):
                        if col not in col_names:
                            conn.execute(
                                text(f"ALTER TABLE users ADD COLUMN {col} {col_type}")
                            )
                    conn.commit()

            # Local databases created before lira support
            if "applications" in existing and not IS_PRODUCTION:
                col_names = {c["name"] for c in inspector.get_columns("applications")}
                with db.engine.connect() as conn:
                    for col, col_type in (
                        ("currency", "VARCHAR(3)"),
                        ("currency_rate", "FLOAT"),
                    ):
                        if col not in col_names:
                            conn.execute(
                                text(
                                    f"ALTER TABLE applications ADD COLUMN {col} {col_type}"
                                )
                            )
                    conn.commit()
        except Exception as e:
            logger.error("Error checking/migrating DB schema: %s", e)

        # Auto-train NLP model on startup if local mode is active (runs inside app context)
        try:
            if os.getenv("AI_ASSISTANT_PROVIDER", "").strip().lower() == "local":
                from train_local_nlp import train_and_save

                train_and_save()
                logger.info("Local NLP model auto-trained from DB data")
        except Exception as _exc:
            logger.warning("Could not auto-train NLP model: %s", _exc)

    _app_configured = True
    return _app


# ---------------------------------------------------------------------------
# Initialize the application at module load time
# ---------------------------------------------------------------------------
create_app()


if __name__ == "__main__":

    print("\n" + "=" * 60)
    print("FinWise Credit Risk API v2 - Secure Server")
    print("=" * 60)
    print(f"  Primary model  : {PRODUCTION_MODEL_PATH}")
    print(
        f"  Canary model   : {CANARY_MODEL_PATH} ({'loaded' if CANARY_MODEL else 'NOT FOUND'})"
    )
    print(f"  Routing mode   : {router.mode} (canary {router.canary_percent}%)")
    if SHAP_AVAILABLE is True:
        shap_state = "enabled"
    elif SHAP_AVAILABLE is False:
        shap_state = "disabled"
    else:
        shap_state = "on-demand"
    print(f"  SHAP           : {shap_state}")
    print(f"  Prometheus     : {'enabled' if PROM_AVAILABLE else 'disabled'}")
    print("\n  Health  : http://127.0.0.1:5000/health")
    print("  Startup : http://127.0.0.1:5000/health/startup")
    print("  Metrics : http://127.0.0.1:5000/metrics")
    print("  Login   : POST http://127.0.0.1:5000/auth/login")
    print("  Predict : POST http://127.0.0.1:5000/degerlendir")
    print("\nCtrl+C to stop\n")

    host = os.getenv("HOST", "127.0.0.1")
    port = 5000

    try:
        from waitress import serve

        print(f"Serving via Waitress on http://{host}:{port}")
        serve(app, host=host, port=port, threads=4)
    except ImportError:
        print(f"Waitress not found - using Flask dev server on http://{host}:{port}")
        app.run(host=host, port=port, debug=False, threaded=True, use_reloader=False)
