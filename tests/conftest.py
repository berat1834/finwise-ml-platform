"""
Pytest Configuration and Shared Fixtures
"""

import pytest
import sys
import os
import secrets
import shutil
import tempfile
from pathlib import Path

# Add project root and backend to path
_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(_ROOT))
sys.path.insert(0, str(_ROOT / "backend"))

# The app is configured at import time, so the isolated test settings must be in
# place before importing it. Otherwise tests write to the development database.
_TEST_DIR = tempfile.mkdtemp(prefix="finwise-tests-")
os.environ["DATABASE_URL"] = "sqlite:///" + (Path(_TEST_DIR) / "test.db").as_posix()
os.environ["JWT_SECRET_KEY"] = secrets.token_hex(32)
os.environ["SECRET_KEY"] = secrets.token_hex(32)
os.environ["AI_ASSISTANT_PROVIDER"] = ""  # skip NLP auto-training on startup
os.environ["FRAUD_DEMO_INCOME_CHECK"] = "false"

from app_v2_secure import app as flask_app, db, limiter, _auth_failures
from models import User, Application, ManualOverride, AuditLog
from werkzeug.security import generate_password_hash


@pytest.fixture(scope="session")
def app():
    """Create application for testing"""
    flask_app.config["TESTING"] = True
    flask_app.config["WTF_CSRF_ENABLED"] = False
    flask_app.config["RATELIMIT_ENABLED"] = False
    limiter.enabled = False
    _auth_failures.clear()

    # Create tables
    with flask_app.app_context():
        assert _TEST_DIR in str(
            Path(db.engine.url.database)
        ), "tests must not use a real database"
        db.create_all()

        # Create test user
        test_user = User.query.filter_by(username="testuser").first()
        if not test_user:
            test_user = User(
                username="testuser",
                email="test@example.com",
                password_hash=generate_password_hash("testpass123"),
                role="analyst",
            )
            db.session.add(test_user)

        admin_user = User.query.filter_by(username="admin_test").first()
        if not admin_user:
            admin_user = User(
                username="admin_test",
                email="admin_test@example.com",
                password_hash=generate_password_hash("AdminPass123"),
                role="admin",
            )
            db.session.add(admin_user)

        db.session.commit()

    yield flask_app

    # Cleanup
    with flask_app.app_context():
        db.session.remove()
        db.engine.dispose()
    shutil.rmtree(_TEST_DIR, ignore_errors=True)


@pytest.fixture
def client(app):
    """Test client"""
    return app.test_client()


@pytest.fixture
def auth_token(client):
    """Get JWT token for authenticated requests"""
    response = client.post(
        "/auth/login", json={"username": "testuser", "password": "testpass123"}
    )
    data = response.get_json()
    return data["access_token"]


@pytest.fixture
def auth_headers(auth_token):
    """Headers with JWT token"""
    return {"Authorization": f"Bearer {auth_token}", "Content-Type": "application/json"}


@pytest.fixture
def admin_auth_token(client):
    """Get JWT token for admin user."""
    response = client.post(
        "/auth/login", json={"username": "admin_test", "password": "AdminPass123"}
    )
    data = response.get_json()
    return data["access_token"]


@pytest.fixture
def admin_auth_headers(admin_auth_token):
    """Headers with admin JWT token."""
    return {
        "Authorization": f"Bearer {admin_auth_token}",
        "Content-Type": "application/json",
    }


@pytest.fixture
def sample_application_data():
    """Sample credit application data"""
    return {
        "person_age": 30,
        "person_income": 50000.0,
        "person_emp_length": 5,
        "loan_amnt": 10000.0,
        "loan_int_rate": 8.5,
        "loan_percent_income": 0.2,
        "cb_person_cred_hist_length": 10,
        "person_home_ownership": "RENT",
        "loan_intent": "PERSONAL",
        "loan_grade": "B",
        "cb_person_default_on_file": "N",
    }


@pytest.fixture
def high_risk_application_data():
    """High risk application data"""
    return {
        "person_age": 22,
        "person_income": 25000.0,
        "person_emp_length": 1,
        "loan_amnt": 20000.0,
        "loan_int_rate": 15.5,
        "loan_percent_income": 0.8,
        "cb_person_cred_hist_length": 2,
        "person_home_ownership": "RENT",
        "loan_intent": "DEBTCONSOLIDATION",
        "loan_grade": "F",
        "cb_person_default_on_file": "Y",
    }


@pytest.fixture
def db_session(app):
    """Database session for testing"""
    with app.app_context():
        # Clean up any leftover test-specific entities before running test
        db.session.query(User).filter(
            User.username.in_(["newuser", "testuser2", "duplicate"])
        ).delete(synchronize_session=False)
        db.session.commit()
        try:
            yield db.session
        finally:
            db.session.rollback()
            try:
                db.session.query(User).filter(
                    User.username.in_(["newuser", "testuser2", "duplicate"])
                ).delete(synchronize_session=False)
                db.session.commit()
            except Exception:
                db.session.rollback()
