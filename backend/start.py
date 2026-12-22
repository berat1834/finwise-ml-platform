# -*- coding: utf-8 -*-
"""
FinWise ML Platform — Development Server Launcher

This script ensures the backend starts correctly regardless of which
directory the process is launched from. It:
  1. Changes CWD to backend/ (so relative paths resolve correctly)
  2. Loads backend/.env with python-dotenv (if available)
  3. Imports and runs the Flask/Waitress app
"""
import os
import sys

# Always set CWD to the directory containing this script (backend/)
_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
os.chdir(_BACKEND_DIR)

# Ensure backend/ is on sys.path for imports
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

# Load .env from backend/ directory
_env_path = os.path.join(_BACKEND_DIR, ".env")
try:
    from dotenv import load_dotenv

    load_dotenv(_env_path, override=False)
except ImportError:
    # python-dotenv not installed — env vars must be set externally
    pass


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    print("\n" + "=" * 60)
    print("  KREDİ RİSK ANALİZİ SİSTEMİ — FinWise ML Platform")
    print("=" * 60)
    print(f"\n  Working directory : {os.getcwd()}")
    print(f"  Python            : {sys.executable}")
    print(f"  .env loaded       : {os.path.exists(_env_path)}")
    print()
    print("  Endpoints:")
    print(f"  - Web     : http://localhost:{port}")
    print(f"  - Health  : http://localhost:{port}/health")
    print(f"  - API     : POST http://localhost:{port}/degerlendir")
    print(f"  - Login   : POST http://localhost:{port}/auth/login")
    print(f"  - Swagger : http://localhost:{port}/apidocs")
    print("\n  Ctrl+C ile durdurun\n")

    try:
        from app_v2_secure import create_app

        app = create_app()
    except ImportError as e:
        print(f"[ERROR] Failed to import app_v2_secure: {e}")
        sys.exit(1)

    # Local only by default; set HOST=0.0.0.0 to allow other devices on the network.
    host = os.getenv("HOST", "127.0.0.1")

    # Use waitress if available (production-grade), else Flask dev server
    try:
        from waitress import serve

        print("[OK] Starting with Waitress WSGI server")
        serve(app, host=host, port=port)
    except ImportError:
        print("[WARN] Waitress not installed, using Flask dev server")
        app.run(host=host, port=port, debug=False, threaded=True, use_reloader=False)
