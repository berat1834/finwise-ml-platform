import os
import secrets
import sys

# Ensure backend directory is in sys.path
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _BACKEND_DIR)

from app_v2_secure import create_app, db
from app.models.models import User

app = create_app()

from werkzeug.security import generate_password_hash

with app.app_context():
    db.create_all()
    if User.query.filter_by(username="admin").first():
        print("Admin user already exists; left unchanged.")
    else:
        password = os.getenv("ADMIN_PASSWORD") or secrets.token_urlsafe(16)
        db.session.add(
            User(
                username="admin",
                email="admin@finwise.local",
                role="admin",
                password_hash=generate_password_hash(password),
            )
        )
        db.session.commit()
        if os.getenv("ADMIN_PASSWORD"):
            print("Admin user created with the password from ADMIN_PASSWORD.")
        else:
            print(f"Admin user created. Password (shown once): {password}")
